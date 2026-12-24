"""outro3d.py - Grounded-horror GL HDR 3-shot outro for FILE 00 // DEPOT 114.

  1. ``draw_inspect(surface, t)`` - Claustrophobic push-in over the pried-open
     ``MEDICAL // 114`` crate beneath a dying tungsten inspection lamp: blank
     Y-6 service-record ledgers, stamped dossiers, brass medal blanks, dried
     smears, and smoked-glass Manifest 114 dossier card (VO_471).
  2. ``draw_yard3d(surface, t)`` - Rain-slicked night depot yard: flickering
     sodium lamp, parked ``krap_van``, GPU 3D rain streaks, Biribel stepping
     out with his Fallow 12 shotgun glancing back at the strobing crimson bay
     doorway where the gaunt pale Witness leans — then vanishes across the
     hard blackout cut at t=2.7..3.1 s.
  3. ``draw_depot3d(surface, t)`` - Cold bleak blue-grey dawn shaft slicing
     through the barred clerestory onto the emptied crate, scattered blank Y-6
     sheets, dark drag marks leading out of frame, and a faint sickly Zarya
     PK-86 CRT, ending on a VHS tracking tear and tape-erasure cut (VO_456).

Uses ``GLRenderer`` HDR ``flush_to`` + bloom + ``winter_noir`` LUT +
``set_sun_shadow`` + zero ``cpu_sprites``, with clean ``SoftwareRenderer``
fallback parity.
"""
from __future__ import annotations

import math

import pygame

from core.config import SCENE_H, WIDTH
from cutscenes import m6fx3d as _fx
from cutscenes.cast3d import humanoid3d
from engine.anim import locomotion_pose, mask_pose
from engine3d import look as _look
from engine3d import Light, Mesh, POSES, Renderer, box, tex
from engine3d.core import m_apply, quad_xz, rot_y
from engine3d.hold import hold_cached
from engine3d.rig import shotgun_pump_mesh
from game import grade3d_luts as _luts

from . import depot_world as W

_FILM_W, _FILM_H = 800, 358
_CACHE = {
    "r": {},
    "buf": {},
    "hum": {},
    "pump": None,
    "scan": None,
    "vig": None,
    "sets": {},
}


def _buf_size():
    try:
        from mobile import is_mobile
        if is_mobile():
            return (480, 214)
    except Exception:
        pass
    return (_FILM_W, _FILM_H)


def _renderer(slot):
    size = _buf_size()
    r = _CACHE["r"].get(slot)
    buf = _CACHE["buf"].get(slot)
    if r is None or buf is None or buf.get_size() != size:
        r = Renderer(size[0], size[1], fog=(6, 7, 10), fog_start=4.0, fog_end=18.0)
        if getattr(r, "backend", "") != "gl":
            sw = (448, 200)
            r.resize(*sw)
            buf = pygame.Surface(sw)
        else:
            buf = pygame.Surface(size)
        _CACHE["r"][slot] = r
        _CACHE["buf"][slot] = buf
    return r, buf


def _dyn(mesh):
    return [(f[0], f[1], f[2], f[3], None, f[4], *f[5:]) for f in mesh.faces]


def _pump_mesh():
    pm = _CACHE["pump"]
    if pm is None:
        pm = shotgun_pump_mesh()
        _CACHE["pump"] = pm
    return pm


def _hum(key):
    h = _CACHE["hum"].get(key)
    if h is not None:
        return h
    if key == "biribel":
        h = W.biribel_y6_hum("shotgun")
    else:
        h = humanoid3d(
            "krap",
            jacket=(22, 20, 22),
            long_coat=(16, 15, 17),
            coat_len=0.56,
            pants=(12, 11, 13),
            boots=(8, 7, 8),
            hair=(10, 9, 10),
            skin=(178, 170, 162),
            vest=None,
            pouches=False,
            accent=None,
            helmet=None,
            hat=None,
            cap=None,
            epaulets=None,
            medal=None,
            tie=None,
            lapel=None,
            shirt=None,
            buckle=None,
            rifle=None,
            bulk=0.80,
            scale=1.06,
        )
    _CACHE["hum"][key] = h
    return h


def _smooth(u):
    u = max(0.0, min(1.0, float(u)))
    return u * u * (3.0 - 2.0 * u)


def _clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else (hi if v > hi else v)


def _band_rect():
    bh = min(404, max(320, SCENE_H - 12))
    return pygame.Rect(0, 148, WIDTH, bh)


def _rot_flat_quad(cx, cz, w, d, y, ang_deg, col, layer=1):
    """Flat horizontal sheet/decal rotated around Y so papers look scattered."""
    hw, hd = w * 0.5, d * 0.5
    ar = math.radians(ang_deg)
    ca, sa = math.cos(ar), math.sin(ar)
    pts = []
    for lx, lz in ((-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd)):
        pts.append((cx + lx * ca - lz * sa, y, cz + lx * sa + lz * ca))
    m = Mesh()
    m.face(pts, col, layer=layer, double=True)
    return m


def _blood_handprint(cx, cy, cz, normal_z=-1.0, scale=1.0, col=(86, 11, 13)):
    """Organic smeared bloody palm + dragged tapered finger streaks on a wall."""
    m = Mesh()
    s = scale
    # Irregular 7-pt smeared palm polygon (flat quad against the vertical face)
    pts = [
        (cx - 0.048 * s, cy + 0.030 * s, cz),
        (cx + 0.042 * s, cy + 0.042 * s, cz),
        (cx + 0.056 * s, cy - 0.008 * s, cz),
        (cx + 0.038 * s, cy - 0.056 * s, cz),
        (cx + 0.006 * s, cy - 0.088 * s, cz),
        (cx - 0.032 * s, cy - 0.058 * s, cz),
        (cx - 0.052 * s, cy - 0.012 * s, cz),
    ]
    m.face(pts, col, layer=1, double=True)
    # Four slightly splayed, uneven dragged finger smears (tapered quads)
    for fx, fw, fh, skew in (
        (-0.040, 0.013, 0.082, -0.010),
        (-0.015, 0.015, 0.118, -0.004),
        (0.013, 0.014, 0.112, 0.003),
        (0.039, 0.012, 0.078, 0.011),
    ):
        fz = cz + normal_z * 0.001
        m.face([
            (cx + (fx - fw * 0.5) * s, cy + 0.038 * s, fz),
            (cx + (fx + fw * 0.5) * s, cy + 0.038 * s, fz),
            (cx + (fx + skew + fw * 0.34) * s, cy + (0.038 + fh) * s, fz),
            (cx + (fx + skew - fw * 0.34) * s, cy + (0.038 + fh) * s, fz),
        ], col, layer=1, double=True)
    # Two thin downward coagulated drip streaks
    dark = (max(0, col[0] - 22), 8, 9)
    for dx, dl, dw in ((-0.018, 0.22, 0.011), (0.022, 0.34, 0.009)):
        m.face([
            (cx + (dx - dw * 0.5) * s, cy - 0.04 * s, cz),
            (cx + (dx + dw * 0.5) * s, cy - 0.04 * s, cz),
            (cx + (dx + dw * 0.25) * s, cy - (0.04 + dl) * s, cz),
            (cx + (dx - dw * 0.25) * s, cy - (0.04 + dl) * s, cz),
        ], dark, layer=1, double=True)
    return m


def _blood_blot(cx, cz, rx, rz, y, seed, col=(82, 11, 13), n=8, layer=1):
    """Irregular ragged organic horizontal blood blot/puddle polygon."""
    pts = []
    for i in range(n):
        a = i * (math.tau / float(n))
        wob = 0.62 + 0.48 * (0.5 + 0.5 * math.sin(a * 3.0 + seed * 1.7)) * (0.72 + 0.36 * math.cos(a * 2.0 - seed * 2.3))
        pts.append((cx + math.cos(a) * rx * wob, y, cz + math.sin(a) * rz * wob))
    m = Mesh()
    m.face(pts, col, layer=layer, double=True)
    return m


def _blood_wall_splat(cx, cy, cz, rx, ry, seed, col=(72, 11, 13), axis="z", drips=3):
    """Irregular clustered vertical arterial splatter + thin tapering drips."""
    m = Mesh()
    pts = []
    for i in range(7):
        a = i * (math.tau / 7.0)
        wob = 0.56 + 0.52 * (0.5 + 0.5 * math.sin(a * 3.0 + seed * 2.1))
        du, dv = math.cos(a) * rx * wob, math.sin(a) * ry * wob
        pts.append((cx + du, cy + dv, cz) if axis == "z" else (cx, cy + dv, cz + du))
    m.face(pts, col, layer=1, double=True)
    dark = (max(0, col[0] - 18), 8, 10)
    for di in range(drips):
        off = ((di - (drips - 1) * 0.5) * rx * 0.72) + math.sin(seed + di * 3.1) * rx * 0.14
        dl = ry * (1.2 + 0.9 * (0.5 + 0.5 * math.sin(seed * 1.9 + di * 2.7)))
        dw = max(0.010, rx * 0.085)
        if axis == "z":
            m.face([(cx + off - dw, cy, cz), (cx + off + dw, cy, cz),
                    (cx + off + dw * 0.3, cy - dl, cz), (cx + off - dw * 0.3, cy - dl, cz)],
                   dark, layer=1, double=True)
        else:
            m.face([(cx, cy, cz + off - dw), (cx, cy, cz + off + dw),
                    (cx, cy - dl, cz + off + dw * 0.3), (cx, cy - dl, cz + off - dw * 0.3)],
                   dark, layer=1, double=True)
    # Fine satellite flecks
    for fi in range(4):
        fa = seed * 1.3 + fi * 1.65
        fr = 1.25 + 0.35 * (fi % 2)
        du, dv = math.cos(fa) * rx * fr, math.sin(fa) * ry * fr
        sr = max(0.014, min(rx, ry) * (0.14 + 0.05 * (fi % 2)))
        if axis == "z":
            m.face([(cx + du - sr, cy + dv, cz), (cx + du, cy + dv + sr, cz),
                    (cx + du + sr, cy + dv, cz), (cx + du, cy + dv - sr, cz)],
                   col, layer=1, double=True)
        else:
            m.face([(cx, cy + dv, cz + du - sr), (cx, cy + dv + sr, cz + du),
                    (cx, cy + dv, cz + du + sr), (cx, cy + dv - sr, cz + du)],
                   col, layer=1, double=True)
    return m


def _blood_pool(cx, cz, rx, rz, y=0.015, outer=(54, 9, 11), inner=(86, 12, 15), drips=()):
    """Layered organic coagulated pool + glossy arterial core + satellite drops."""
    m = Mesh()
    seed = cx * 3.1 + cz * 5.7
    m.add(_blood_blot(cx, cz, rx, rz, y, seed, col=outer, n=10))
    m.add(_blood_blot(cx + rx * 0.08, cz - rz * 0.06, rx * 0.72, rz * 0.66, y + 0.001, seed + 1.9, col=inner, n=9))
    m.add(_blood_blot(cx - rx * 0.16, cz + rz * 0.14, rx * 0.48, rz * 0.40, y + 0.002, seed + 4.1,
                      col=(max(0, inner[0] - 18), 9, 11), n=7))
    for i, (dx, dz, dw, dd, ang) in enumerate(drips):
        m.add(_blood_blot(cx + dx, cz + dz, dw * 0.55, dd * 0.55, y + 0.001, seed + i * 2.3 + ang * 0.1, col=inner, n=7))
    return m


def _vignette_surf(w, h):
    sc = _CACHE.get("vig")
    if sc is not None and sc.get_size() == (w, h):
        return sc
    sc = pygame.Surface((w, h), pygame.SRCALPHA)
    steps = 16
    for i in range(steps):
        u = i / float(steps - 1)
        alpha = int(170 * (u ** 2.2))
        if alpha <= 0:
            continue
        pad_x = int((1.0 - u) * w * 0.44)
        pad_y = int((1.0 - u) * h * 0.44)
        thick_x = max(12, w // (steps * 2) + 12)
        thick_y = max(10, h // (steps * 2) + 10)
        col = (3, 4, 6, alpha)
        # Edge bands (fast, zero per-pixel Python loop, deep corners)
        sc.fill(col, (0, 0, w, max(0, pad_y // 3 + thick_y)))
        sc.fill(col, (0, h - max(0, pad_y // 3 + thick_y), w, max(0, pad_y // 3 + thick_y)))
        sc.fill(col, (0, 0, max(0, pad_x // 4 + thick_x), h))
        sc.fill(col, (w - max(0, pad_x // 4 + thick_x), 0, max(0, pad_x // 4 + thick_x), h))
    # Subtle soft-edge inner frame tightening the corners
    corner = pygame.Surface((w, h), pygame.SRCALPHA)
    cx, cy = w * 0.5, h * 0.5
    for k in range(10):
        t = k / 9.0
        ew = int(w * (1.18 - 0.16 * t))
        eh = int(h * (1.22 - 0.22 * t))
        a = int(18 + 20 * t)
        pygame.draw.ellipse(corner, (0, 0, 0, a), (int(cx - ew * 0.5), int(cy - eh * 0.5), ew, eh), 28)
    sc = pygame.Surface((w, h), pygame.SRCALPHA)
    # Build smooth radial alpha mask in one vectorized numpy pass if present
    try:
        import numpy as np
        import pygame.surfarray as sa
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        nx = (xx - w * 0.5) / (w * 0.52)
        ny = (yy - h * 0.5) / (h * 0.52)
        rr = np.sqrt(nx * nx + ny * ny)
        alpha = np.clip((rr - 0.42) / 0.88, 0.0, 1.0) ** 1.75 * 192.0
        arr_rgb = sa.pixels3d(sc)
        arr_rgb[:, :, 0] = 3
        arr_rgb[:, :, 1] = 4
        arr_rgb[:, :, 2] = 6
        del arr_rgb
        arr_a = sa.pixels_alpha(sc)
        arr_a[:, :] = alpha.T.astype(np.uint8)
        del arr_a
    except Exception:
        sc.blit(corner, (0, 0))
    _CACHE["vig"] = sc
    return sc


def _flush_band(surface, r, buf, band, *, lut_name="winter_noir", bloom=0.26,
                bloom_knee=0.88, stamp_text=None, crimson=False, t_ms=0,
                dim_veil=0):
    from ui import kit as _kit
    surface.fill((0, 0, 0))
    sub = surface.subsurface(band)
    if getattr(r, "backend", "") == "gl":
        r.flush_to(sub, post={
            "bloom": bloom,
            "bloom_knee": bloom_knee,
            "lut3d": _luts.preset(lut_name),
            "dither_step": 0,
        })
    else:
        r.flush(buf)
        pygame.transform.scale(buf, (band.width, band.height), sub)
        # Keep software parity moody & cold without blowing out highlights
        cool = pygame.Surface((band.width, band.height), pygame.SRCALPHA)
        cool.fill((4, 8, 14, 38))
        sub.blit(cool, (0, 0))

    if dim_veil > 0:
        dv = pygame.Surface((band.width, band.height), pygame.SRCALPHA)
        dv.fill((2, 2, 4, min(255, int(dim_veil))))
        sub.blit(dv, (0, 0))

    sc = _CACHE.get("scan")
    if sc is None or sc.get_size() != (band.width, band.height):
        sc = pygame.Surface((band.width, band.height), pygame.SRCALPHA)
        for yy in range(0, band.height, 3):
            pygame.draw.line(sc, (0, 0, 0, 30), (0, yy), (band.width, yy), 1)
        _CACHE["scan"] = sc
    surface.blit(sc, (band.x, band.y))
    surface.blit(_vignette_surf(band.width, band.height), (band.x, band.y))

    hc = (128, 44, 40) if crimson else (72, 68, 62)
    pygame.draw.line(surface, hc, (0, band.y), (WIDTH, band.y), 1)
    pygame.draw.line(surface, hc, (0, band.bottom - 1), (WIDTH, band.bottom - 1), 1)

    m, ln = 14, 14
    for cx, cy, dx, dy in (
        (m, band.y + m, 1, 1), (WIDTH - m, band.y + m, -1, 1),
        (m, band.bottom - m, 1, -1), (WIDTH - m, band.bottom - m, -1, -1),
    ):
        pygame.draw.line(surface, hc, (cx, cy), (cx + dx * ln, cy), 1)
        pygame.draw.line(surface, hc, (cx, cy), (cx, cy + dy * ln), 1)

    if stamp_text:
        rf = _kit.font(11, "bold")
        rs = rf.render(stamp_text, True, (212, 98, 86) if crimson else (178, 166, 142))
        sx = WIDTH - rs.get_width() - 26
        sy = band.y + 18
        pygame.draw.rect(surface, (10, 9, 11), (sx - 18, sy - 4, rs.get_width() + 26, 20))
        pygame.draw.rect(surface, hc, (sx - 18, sy - 4, rs.get_width() + 26, 20), 1)
        if (t_ms // 550) % 2 == 0:
            pygame.draw.circle(surface, (196, 46, 40), (sx - 9, sy + 6), 3)
        surface.blit(rs, (sx, sy))


def _get_set(key, builder, detailed):
    ck = (key, bool(detailed))
    m = _CACHE["sets"].get(ck)
    if m is None:
        m = _CACHE["sets"][ck] = builder(detailed)
    return m


def _has_legacy_red_emissive(mesh):
    """Detect the legacy bright emissive red core in older depot_world builds."""
    for f in mesh.faces:
        col = f[1]
        em = bool(len(f) >= 5 and f[4])
        if em and len(col) >= 3 and col[0] > 180 and col[1] < 80 and col[2] < 80:
            return True
    return False


def _build_canon_open_crate(cx, cz):
    """Fallback grounded archival crate (blank Y-6 ledgers, dossiers, brass blanks)."""
    wood = tex("crate", like=(88, 70, 48))
    dark_w = tex("crate", like=(50, 38, 26))
    iron = tex("steel", like=(36, 40, 44))
    m = Mesh()
    # Hollow body + iron strapping
    m.add(box(1.32, 0.24, 1.02, wood, center=(cx, 0.12, cz)))
    m.add(box(0.09, 0.80, 1.02, dark_w, center=(cx - 0.615, 0.40, cz)))
    m.add(box(0.09, 0.80, 1.02, dark_w, center=(cx + 0.615, 0.40, cz)))
    m.add(box(1.32, 0.80, 0.09, dark_w, center=(cx, 0.40, cz + 0.465)))
    m.add(box(1.32, 0.60, 0.09, wood, center=(cx, 0.30, cz - 0.465)))
    for sx in (-0.64, 0.64):
        for sz in (-0.49, 0.49):
            m.add(box(0.08, 0.82, 0.08, iron, center=(cx + sx, 0.41, cz + sz)))
    # Muted MEDICAL // 114 painted stencil panel + faded cross (non-emissive)
    m.add(box(0.56, 0.26, 0.025, (158, 152, 138), center=(cx, 0.36, cz - 0.515)))
    m.add(box(0.14, 0.045, 0.03, (112, 32, 28), center=(cx - 0.15, 0.36, cz - 0.520)))
    m.add(box(0.045, 0.14, 0.03, (112, 32, 28), center=(cx - 0.15, 0.36, cz - 0.520)))
    m.add(box(0.18, 0.08, 0.03, (132, 114, 72), center=(cx + 0.12, 0.36, cz - 0.520)))

    # Dark interior false floor & olive Guard lockbox pushed crooked inside
    m.add(box(1.10, 0.18, 0.80, (16, 15, 16), center=(cx, 0.31, cz)))
    lockbox = box(0.46, 0.20, 0.34, (48, 52, 42), center=(0.0, 0.10, 0.0))
    lockbox.add(box(0.48, 0.04, 0.36, (38, 42, 34), center=(0.0, 0.21, 0.0)))
    lockbox.add(box(0.10, 0.05, 0.04, (96, 86, 56), center=(0.0, 0.12, -0.18)))
    m.add(lockbox, rot_y(-11.0), (cx - 0.24, 0.40, cz + 0.08))

    # Yellowed blank Y-6 service-record ledger stacks + stamped dossier folders
    ledger1 = box(0.36, 0.075, 0.28, (186, 174, 142), center=(0.0, 0.038, 0.0))
    ledger1.add(box(0.37, 0.015, 0.29, (64, 58, 48), center=(0.0, 0.076, 0.0)))
    ledger1.add(box(0.32, 0.016, 0.24, (198, 188, 156), center=(0.0, 0.090, -0.01)))
    m.add(ledger1, rot_y(12.0), (cx + 0.20, 0.40, cz - 0.04))

    folder = box(0.32, 0.028, 0.24, (132, 118, 92), center=(0.0, 0.014, 0.0))
    folder.add(box(0.26, 0.016, 0.20, (194, 184, 154), center=(0.01, 0.028, 0.0)))
    # Tiny dark non-emissive Guard wax seal stamp on the dossier
    folder.add(box(0.055, 0.012, 0.055, (104, 24, 22), center=(0.08, 0.038, -0.05)))
    m.add(folder, rot_y(-18.0), (cx + 0.10, 0.49, cz + 0.05))

    # Brass medal blanks glinting sharply inside the tray
    for bx, bz, rot in ((0.06, -0.24, 10.0), (0.20, -0.28, 34.0), (0.34, -0.20, -22.0)):
        disc = box(0.095, 0.022, 0.095, (206, 170, 80), center=(0.0, 0.011, 0.0))
        disc.add(box(0.052, 0.018, 0.052, (108, 36, 32), center=(0.0, 0.020, 0.042)))
        m.add(disc, rot_y(rot), (cx + bx, 0.405, cz + bz))

    # Fresh dark arterial smear & wet blood across front lip + ledger corner
    m.add(box(0.38, 0.026, 0.14, (78, 12, 14), center=(cx + 0.04, 0.635, cz - 0.45)))
    m.add(box(0.18, 0.020, 0.08, (96, 14, 16), center=(cx + 0.24, 0.51, cz - 0.09)))
    m.add(box(0.06, 0.018, 0.06, (108, 15, 17), center=(cx + 0.08, 0.525, cz + 0.04)))
    m.add(box(0.26, 0.18, 0.03, (74, 11, 13), center=(cx - 0.26, 0.28, cz - 0.520)))
    m.add(box(0.09, 0.24, 0.03, (56, 9, 11), center=(cx + 0.34, 0.22, cz - 0.520)))

    # Lid knocked crooked beside crate with manifest sheet & dark wax seal
    lid = box(1.34, 0.08, 1.04, dark_w, center=(0.0, 0.04, 0.0))
    lid.add(box(0.42, 0.018, 0.32, (178, 168, 140), center=(-0.18, 0.088, -0.06)))
    lid.add(box(0.08, 0.018, 0.08, (98, 24, 22), center=(0.14, 0.092, 0.08)))
    m.add(lid, rot_y(24.0), (cx - 0.90, 0.0, cz + 0.78))
    return m


# ── SHOT 1: Claustrophobic Inspection of Manifest 114 Crate (VO_471) ─────


def _bulb_flicker(t_ms):
    """Dying tungsten inspection bulb curve: tense irregular voltage dips."""
    s = t_ms * 0.001
    v = 0.94 + 0.06 * math.sin(s * 23.0) + 0.04 * math.sin(s * 57.0)
    if 780 <= t_ms <= 940:
        u = abs(t_ms - 860) / 80.0
        v *= 0.24 + 0.76 * (u * u)
    elif 1820 <= t_ms <= 2010:
        v *= 0.50 if ((t_ms // 45) % 2 == 0) else 0.92
    return _clamp(v, 0.18, 1.04)


def _build_inspect_set(detailed):
    floor_c = tex("concrete", like=(44, 46, 50))
    wall_c = tex("concrete", like=(28, 29, 33))
    steel = tex("steel", like=(30, 32, 36))
    m = Mesh()
    # Enclosed dark cellar vault
    m.add(quad_xz(-5.8, -5.2, 5.8, 4.2, 0.0, floor_c, layer=0, seg=1.0))
    m.add(box(11.6, 3.6, 0.32, wall_c, center=(0.0, 1.8, 3.05)))
    m.add(box(11.6, 0.26, 0.38, (18, 18, 22), center=(0.0, 0.13, 3.00)))
    m.add(box(0.32, 3.6, 9.6, (24, 25, 29), center=(-4.2, 1.8, -0.6)))
    m.add(box(0.32, 3.6, 9.6, (24, 25, 29), center=(4.2, 1.8, -0.6)))
    m.add(box(11.6, 0.22, 9.6, (14, 15, 18), center=(0.0, 3.55, -0.6)))
    m.add(box(0.55, 3.6, 0.55, (24, 25, 28), center=(-2.5, 1.8, 2.75)))
    m.add(box(0.55, 3.6, 0.55, (24, 25, 28), center=(2.5, 1.8, 2.75)))
    # Overhead rusted conduit pipe
    m.add(box(8.8, 0.10, 0.10, tex("rust", like=(52, 38, 34)), center=(0.0, 3.02, 1.65)))
    m.add(box(8.8, 0.08, 0.08, steel, center=(0.0, 2.86, 1.82)))

    # Fresh dark blood pool spilling from beneath Crate 114 + arterial splatter
    m.add(_blood_pool(
        -0.36, -0.58, 1.05, 0.62, y=0.014,
        outer=(56, 9, 11), inner=(92, 13, 16),
        drips=(
            (0.92, -0.22, 0.24, 0.18, 22.0),
            (1.16, -0.05, 0.13, 0.10, -14.0),
            (-0.98, -0.34, 0.28, 0.20, 38.0),
            (-0.22, -0.78, 0.22, 0.15, -28.0),
            (0.42, -0.68, 0.16, 0.12, 12.0),
            (0.68, -0.46, 0.11, 0.09, 54.0),
        ),
    ))
    m.add(quad_xz(-1.18, -1.42, -0.10, -0.82, 0.013, (22, 24, 28), layer=1))
    # Arterial spray streaks & drips down the back vault wall (high-velocity cast)
    for wx, wy, ww, wh, col in (
        (-1.25, 1.15, 0.34, 0.26, (66, 11, 13)),
        (-0.82, 0.92, 0.18, 0.68, (54, 9, 11)),
        (-0.46, 1.48, 0.24, 0.22, (74, 12, 14)),
        (-0.18, 0.72, 0.12, 0.56, (58, 10, 12)),
        (0.28, 1.24, 0.30, 0.20, (62, 10, 12)),
        (0.76, 0.88, 0.14, 0.44, (48, 9, 11)),
        (1.12, 1.38, 0.22, 0.16, (64, 10, 12)),
    ):
        m.add(box(ww, wh, 0.04, col, center=(wx, wy, 2.87)))
    m.add(_blood_handprint(-1.10, 1.22, 2.87, scale=1.35, col=(82, 12, 14)))

    # Background barrels & shelving in deep shadow
    for bx, bz, yaw in ((-2.05, 1.50, 18.0), (-2.68, 1.85, 74.0)):
        bm = W.load_prop_mesh("barrel", target_h=0.92, yaw=yaw, pos=(bx, 0.0, bz)) if detailed else None
        m.add(bm if bm is not None else W._proc_barrel(bx, bz, col=(38, 42, 46)))
    m.add(W._proc_shelf(1.85, 2.20))
    if detailed:
        med = W.load_prop_mesh("medkit", target_h=0.25, yaw=-28.0, pos=(1.12, 0.0, -0.28))
        if med is not None:
            m.add(med)

    # Opened Manifest 114 crate (uses depot_world directly once canon-updated)
    crate = W.build_manifest_crate(-0.36, 0.0, opened=True)
    if _has_legacy_red_emissive(crate):
        crate = _build_canon_open_crate(-0.36, 0.0)
    m.add(crate)

    # Arterial splatter & smeared palm/drips on Crate 114 exterior planks & front rim
    m.add(_blood_wall_splat(-0.74, 0.48, -0.520, 0.13, 0.09, 1.4, col=(86, 12, 14), drips=3))
    m.add(_blood_wall_splat(0.08, 0.42, -0.520, 0.10, 0.08, 4.1, col=(76, 11, 13), drips=2))
    m.add(_blood_wall_splat(0.308, 0.44, -0.18, 0.14, 0.09, 7.2, col=(74, 11, 13), axis="x", drips=3))
    # Organic bloody palm smear & drops across front lip + Y-6 ledger corner
    m.add(_blood_blot(-0.18, -0.46, 0.11, 0.042, 0.652, 2.7, col=(90, 12, 15), n=8))
    m.add(_blood_blot(-0.56, -0.46, 0.06, 0.036, 0.652, 5.3, col=(72, 10, 12), n=7))
    m.add(_blood_blot(-0.02, -0.12, 0.055, 0.040, 0.506, 3.8, col=(98, 13, 16), n=8))
    m.add(_blood_blot(0.08, -0.02, 0.028, 0.024, 0.507, 6.4, col=(82, 11, 14), n=7))
    m.add(_blood_blot(-0.12, -0.18, 0.022, 0.018, 0.507, 9.1, col=(106, 14, 16), n=6))

    # Floor archival dread dressing well clear of crate & crooked lid (blood-stained!)
    for i, (sx, sz, ang, sc_w, sc_d, col, stain) in enumerate((
        (0.56, -0.58, 18.0, 0.25, 0.33, (186, 172, 140), (0.04, -0.06, 0.072, 0.058, (96, 13, 15))),
        (0.76, -0.36, -26.0, 0.23, 0.30, (168, 154, 126), (-0.05, 0.04, 0.052, 0.048, (80, 11, 13))),
        (0.20, -0.84, 42.0, 0.24, 0.31, (180, 166, 136), (0.02, 0.03, 0.064, 0.045, (90, 12, 14))),
        (-0.52, -0.96, -14.0, 0.23, 0.29, (166, 154, 128), (-0.03, -0.05, 0.070, 0.052, (86, 12, 14))),
    )):
        m.add(_rot_flat_quad(sx, sz, sc_w, sc_d, 0.017, ang, col, layer=1))
        stx, stz, sw, sd, scol = stain
        m.add(_blood_blot(sx + stx, sz + stz, sw, sd, 0.019, i * 2.9 + 1.1, col=scol, n=8))
        # Tiny smeared thumbprint fleck on page edge
        m.add(_blood_blot(sx - stx * 0.9, sz - stz * 0.8, 0.018, 0.022, 0.020, i * 4.3, col=(108, 15, 17), n=6))
    # Dropped olive stamped dossier + smeared blood print + glinting brass blank
    df = box(0.28, 0.024, 0.21, (68, 66, 52), center=(0.0, 0.012, 0.0))
    df.add(box(0.055, 0.012, 0.055, (108, 26, 24), center=(0.06, 0.026, -0.04)))
    df.add(box(0.11, 0.008, 0.09, (94, 13, 15), center=(-0.05, 0.025, 0.02)))
    m.add(df, rot_y(-32.0), (0.58, 0.0, -0.90))
    m.add(_rot_flat_quad(0.38, -0.78, 0.085, 0.085, 0.022, 22.0, (198, 164, 76), layer=1))

    # Low-hanging caged tungsten inspection lamp
    m.add(box(0.04, 1.24, 0.04, (28, 30, 34), center=(-0.36, 2.94, 0.0)))
    m.add(box(0.46, 0.12, 0.30, (34, 36, 40), center=(-0.36, 2.34, 0.0)))
    m.add(box(0.24, 0.08, 0.16, (238, 198, 132), center=(-0.36, 2.25, 0.0), emissive=True))
    return m


def draw_inspect(surface, t):
    from ui import kit as _kit
    u = _smooth(t / 2800.0)
    r, buf = _renderer("inspect")
    use_gl = getattr(r, "backend", "") == "gl"
    band = _band_rect()
    flick = _bulb_flicker(t)

    r.fog = (5, 6, 9)
    r.fog_start, r.fog_end = 3.5, 11.4
    r.light = Light(direction=(-0.32, 0.88, -0.28), ambient=0.10, diffuse=0.24,
                    sky=0.05, tint=(0.76, 0.80, 0.90))
    r.light_albedo = True
    r.light_gain = 1.22
    if use_gl:
        r.hdr = True

    eye = (-1.78 + 0.42 * u, 2.24 - 0.34 * u, -3.12 + 0.62 * u)
    tgt = (0.38, 0.36, 0.10)
    r.set_camera(eye, tgt, 45.0)

    r.set_lights([
        {"pos": (-0.36, 2.20, -0.08), "color": (246, 190, 112),
         "intensity": 1.98 * flick, "range": 7.2, "kind": "point"},
        {"pos": (-0.28, 1.05, -0.26), "color": (226, 178, 114),
         "intensity": 0.98 * flick, "range": 3.4, "kind": "point"},
        {"pos": (1.85, 2.05, 1.85), "color": (86, 114, 156),
         "intensity": 0.68, "range": 7.8, "kind": "point"},
    ], cap=4)
    r.set_pools([
        {"pos": (-0.32, 2.15, -0.08), "range": 4.8,
         "color": (238, 184, 108), "hot": (254, 228, 174), "intensity": 1.02 * flick},
        {"pos": (-0.22, 0.92, -0.20), "range": 2.2,
         "color": (216, 170, 106), "hot": (242, 210, 154), "intensity": 0.68 * flick},
    ], cap=4)

    (r.surface if use_gl else buf).fill(r.fog)
    r.begin()
    _look.scene(r, "m0_film")
    if use_gl:
        r.wetness = 0.52
        r.volumetrics = 0.24
        r.dof_strength = 0.32
        r.dof_focus = 3.25
        r.set_sun_shadow((-0.32, -0.88, -0.28), (0.0, 0.0, 0.0), 8.0, k=0.60, col=(0.02, 0.03, 0.06))

    m = _get_set("inspect", _build_inspect_set, use_gl)
    r.add_dynamic(m.verts, _dyn(m))
    r.add_sprite((-0.36, 2.24, 0.0),
                 _fx.sodium_lamp(t, seed=11, radius_m=1.10, intensity=0.62 * flick),
                 layer=_fx.FX_LAYER)
    r.add_sprite((-0.36, 1.98, 0.0),
                 _fx.light_shaft((228, 182, 118), 2.55, 0.32, 1.45, t, seed=14,
                                 intensity=0.12 * flick),
                 layer=_fx.FX_LAYER)
    r.add_sprite((0.05, 0.62, 0.55),
                 _fx.haze((116, 126, 146), 2.2, t, seed=13, intensity=0.09),
                 layer=_fx.FX_LAYER)

    _flush_band(surface, r, buf, band, lut_name="winter_noir", bloom=0.24, bloom_knee=0.90,
                stamp_text="FILE 00 // EXHIBIT 114-A", crimson=False, t_ms=t,
                dim_veil=int((1.0 - flick) * 58))

    # Smoked-glass Manifest 114 dossier card on right third
    slide = _smooth(t / 460.0)
    cw, ch = 304, 260
    cx = WIDTH - cw - 34 + int((1.0 - slide) * 42)
    cy = band.centery - ch // 2 + 6
    card = pygame.Rect(cx, cy, cw, ch)
    bg = pygame.Surface((cw, ch), pygame.SRCALPHA)
    bg.fill((10, 10, 12, 232))
    surface.blit(bg, (cx, cy))
    pygame.draw.rect(surface, (118, 76, 64), card, 1)
    pygame.draw.rect(surface, (162, 54, 44), (cx, cy, 3, ch))

    f_hdr = _kit.font(13, "bold")
    f_lbl = _kit.font(11, "bold")
    f_val = _kit.font(12, "regular")
    surface.blit(f_hdr.render("MANIFEST 114  //  RECOVERED", True, (226, 194, 148)), (cx + 16, cy + 14))
    pygame.draw.line(surface, (68, 56, 48), (cx + 16, cy + 36), (card.right - 16, cy + 36), 1)
    rows = (
        ("DECLARED", "CIVILIAN MEDICAL", (192, 188, 176)),
        ("CONTENTS", "BLANK Y-6 SERVICE LEDGERS", (214, 176, 120)),
        ("TIMESTAMP", "Y-6  (INAUGURATION YEAR)", (198, 166, 102)),
        ("STATUS", "VOSTRAL ORIGIN // SUPPRESSED", (198, 86, 74)),
    )
    for i, (k, v, col) in enumerate(rows):
        ry = cy + 48 + i * 38
        surface.blit(f_lbl.render(k, True, (116, 106, 94)), (cx + 16, ry))
        surface.blit(f_val.render(v, True, col), (cx + 16, ry + 15))

    stamp = pygame.Surface((164, 34), pygame.SRCALPHA)
    pygame.draw.rect(stamp, (148, 36, 32, 34), (0, 0, 164, 34), border_radius=2)
    pygame.draw.rect(stamp, (186, 54, 46, 224), (0, 0, 164, 34), 2, border_radius=2)
    st = _kit.font(11, "bold").render("RECORD ERASED", True, (214, 82, 72))
    stamp.blit(st, (82 - st.get_width() // 2, 10))
    stamp = pygame.transform.rotate(stamp, -5)
    surface.blit(stamp, (card.right - stamp.get_width() - 14, card.bottom - stamp.get_height() - 10))


# ── SHOT 2: Rain-Slicked Yard Escape + Witness Blackout Vanish ───────────


def _yard_strobe(t_ms):
    """Emergency doorway strobe with hard blackout cut at t=2700..3100 ms."""
    if 2700 <= t_ms <= 3100:
        return 0.0
    if 3100 < t_ms <= 3550:
        # Sharp re-ignition slam exposing the empty doorway
        return 1.0 - 0.30 * ((t_ms - 3100) / 450.0)
    sec = t_ms * 0.001
    phase = (t_ms % 920) / 920.0
    # Crisp unnerving pulse so the pale Witness silhouette reads starkly backlit
    if phase < 0.18:
        return 1.0
    if phase < 0.56:
        return 0.28 + 0.32 * (1.0 - (phase - 0.18) / 0.38)
    return 0.32 + 0.38 * max(0.0, math.sin(sec * 8.4))


def _yard_sodium(t_ms):
    """Failing exterior sodium mast sputtering during the blackout cut."""
    if 2700 <= t_ms <= 3060:
        return 0.16 if ((t_ms // 55) % 2 == 0) else 0.30
    s = t_ms * 0.001
    v = 0.88 + 0.08 * math.sin(s * 17.0) + 0.05 * math.sin(s * 41.0)
    if 1250 <= t_ms <= 1390:
        v *= 0.38
    return _clamp(v, 0.15, 1.0)


def _build_yard_set(detailed):
    asph = tex("pavement", like=(28, 32, 38))
    wall_c = tex("concrete", like=(32, 33, 37))
    steel = tex("steel", like=(28, 31, 35))
    crate_t = tex("crate", like=(68, 54, 38))
    m = Mesh()
    m.add(quad_xz(-10.5, -7.0, 10.5, 6.5, 0.0, asph, layer=0, seg=1.6))
    m.add(quad_xz(-1.8, -0.8, 2.8, 3.2, 0.015, (14, 17, 23), layer=1))

    # Depot facade + cracked shutter bay (x = -0.3..1.9); recess stays dark so
    # the dynamic crimson strobe plane drops to pitch black during blackout!
    m.add(box(7.4, 5.0, 0.42, wall_c, center=(-4.0, 2.5, 4.1)))
    m.add(box(7.4, 5.0, 0.42, wall_c, center=(5.6, 2.5, 4.1)))
    m.add(box(2.6, 2.2, 0.42, wall_c, center=(0.8, 3.9, 4.1)))
    m.add(box(17.0, 0.26, 0.58, (20, 22, 26), center=(0.8, 4.98, 4.02)))
    m.add(box(2.2, 0.60, 0.14, tex("metal_rib", like=(40, 44, 48)), center=(0.8, 2.60, 4.00)))
    m.add(box(2.3, 2.75, 0.16, (5, 5, 7), center=(0.8, 1.35, 4.86)))
    # Sickly dim EXIT bulkhead sign (seated cleanly below upper letterbox edge)
    m.add(box(0.72, 0.18, 0.08, (22, 98, 52), center=(0.8, 2.94, 3.84), emissive=True))
    for wx in (-3.6, -1.8):
        m.add(box(1.1, 0.72, 0.08, (10, 12, 17), center=(wx, 2.95, 3.88)))
        for bx in (-0.32, 0.0, 0.32):
            m.add(box(0.05, 0.72, 0.10, (28, 30, 34), center=(wx + bx, 2.95, 3.86)))

    # Yard sodium mast (fixture stays warm muted amber; light/sprite sputters)
    m.add(box(0.14, 4.25, 0.14, steel, center=(-2.8, 2.125, 1.6)))
    m.add(box(0.68, 0.10, 0.12, steel, center=(-2.5, 4.15, 1.6)))
    m.add(box(0.44, 0.10, 0.24, (214, 162, 92), center=(-2.3, 4.06, 1.6), emissive=True))

    # Parked KRAP van on right flank (real mesh on GL, pulled into frame)
    van = W.load_prop_mesh("krap_van", target_h=2.25, yaw=154.0,
                           pos=(4.10, 0.0, 1.65), align_long_x=True) if detailed else None
    m.add(van if van is not None else W._proc_van((4.10, 0.0, 1.65), yaw=154.0))

    m.add(box(1.05, 0.92, 1.0, crate_t, center=(-3.5, 0.46, 2.55)))
    m.add(box(0.78, 0.72, 0.78, crate_t, center=(-3.4, 1.28, 2.60)))
    for bx, bz in ((-2.5, 2.9), (2.55, 2.95)):
        bm = W.load_prop_mesh("barrel", target_h=0.92, yaw=25.0, pos=(bx, 0.0, bz)) if detailed else None
        m.add(bm if bm is not None else W._proc_barrel(bx, bz, col=(38, 42, 46)))
    # Heavy dark steel doorway jambs & recessed industrial header framing the bay
    m.add(box(0.18, 2.72, 0.48, (18, 20, 24), center=(-0.32, 1.36, 4.08)))
    m.add(box(0.18, 2.72, 0.48, (18, 20, 24), center=(1.92, 1.36, 4.08)))
    # Wet organic bloody handprints & downward streaks on both jambs (persist after vanish!)
    m.add(_blood_handprint(-0.29, 1.48, 3.83, scale=1.42, col=(112, 15, 17)))
    m.add(_blood_handprint(1.88, 1.28, 3.83, scale=1.24, col=(94, 13, 15)))
    # Glistening blood drag-trail & rain-thinned crimson smears out of the doorway
    m.add(_blood_pool(
        0.58, 3.25, 0.92, 0.72, y=0.018,
        outer=(64, 10, 12), inner=(108, 15, 18),
        drips=(
            (-0.62, -0.58, 0.30, 0.22, -24.0),
            (0.45, -0.82, 0.24, 0.16, 32.0),
            (-0.18, -1.18, 0.42, 0.26, 14.0),
        ),
    ))
    for dx, dz, dw, dd, ang, col in (
        (0.42, 2.15, 0.26, 1.85, -18.0, (92, 13, 15)),
        (0.84, 2.02, 0.22, 1.72, -16.0, (82, 12, 14)),
        (0.08, 0.65, 0.28, 1.65, -24.0, (78, 11, 14)),
        (0.50, 0.48, 0.20, 1.50, -22.0, (68, 10, 13)),
        (-0.52, -0.68, 0.36, 1.35, -30.0, (74, 11, 13)),
        (-0.10, -0.95, 0.22, 1.05, -26.0, (62, 10, 12)),
    ):
        m.add(_rot_flat_quad(dx, dz, dw, dd, 0.019, ang, col, layer=1))
    # Bloodied splatter clinging to the facade concrete beside the shutter jamb
    m.add(box(0.32, 0.22, 0.03, (82, 12, 14), center=(-0.62, 1.24, 3.88)))
    m.add(box(0.11, 0.44, 0.03, (64, 10, 12), center=(-0.54, 0.86, 3.88)))
    return m


def _door_strobe_mesh(strobe):
    """Multi-band crimson interior depth + wet threshold floor spill (no flat slab)."""
    m = Mesh()
    # Lower core band (brighter blood-crimson near waist/floor)
    for y_c, h_b, z_b, mul in (
        (0.55, 1.12, 4.74, 0.96),
        (1.48, 0.80, 4.76, 0.78),
        (2.14, 0.56, 4.78, 0.46),
    ):
        c = (int(12 + 150 * strobe * mul), int(3 + 20 * strobe * mul), int(3 + 22 * strobe * mul))
        m.add(box(2.14, h_b, 0.06, c, center=(0.8, y_c, z_b), emissive=(strobe > 0.16)))
    # Dark interior vertical pipe/chain silhouette + side return shadows for depth
    m.add(box(0.08, 2.48, 0.12, (20, 8, 9), center=(1.42, 1.24, 4.46)))
    m.add(box(0.16, 2.48, 0.18, (16, 6, 7), center=(-0.18, 1.24, 4.50)))
    m.add(box(0.16, 2.48, 0.18, (16, 6, 7), center=(1.78, 1.24, 4.50)))
    # Subtle crimson wet reflection spilling forward from threshold onto rain-slicked asphalt
    sp = (int(8 + 68 * strobe), int(4 + 12 * strobe), int(6 + 14 * strobe))
    m.add(quad_xz(-0.18, 2.35, 1.78, 4.02, 0.017, sp, layer=1))
    return m


def draw_yard3d(surface, t):
    u = _smooth(t / 4200.0)
    sec = t * 0.001
    r, buf = _renderer("yard")
    use_gl = getattr(r, "backend", "") == "gl"
    band = _band_rect()

    strobe = _yard_strobe(t)
    sodium = _yard_sodium(t)
    blackout = (2700 <= t <= 3100)
    witness_present = (t < 2700)

    r.fog = (4, 6, 11)
    r.fog_start, r.fog_end = 4.6, 18.8
    r.light = Light(direction=(-0.38, 0.78, -0.45), ambient=0.07, diffuse=0.19,
                    sky=0.06, tint=(0.58, 0.70, 0.94))
    r.light_albedo = True
    r.light_gain = 1.18
    if use_gl:
        r.hdr = True

    eye = (-3.75 + 1.15 * u, 1.48 - 0.04 * u, -4.95 + 0.45 * u)
    tgt = (0.48 + 0.14 * u, 1.18, 2.35)
    r.set_camera(eye, tgt, 50.0)

    lights = [
        {"pos": (-2.3, 3.90, 1.6), "color": (242, 178, 96),
         "intensity": 1.65 * sodium, "range": 12.0, "kind": "point"},
        {"pos": (-4.5, 4.5, -2.0), "color": (86, 118, 176),
         "intensity": 0.68, "range": 13.0, "kind": "point"},
    ]
    pools = [
        {"pos": (-2.3, 4.0, 1.6), "range": 5.8,
         "color": (228, 168, 92), "hot": (250, 214, 152), "intensity": 0.92 * sodium},
    ]
    if strobe > 0.02:
        lights.append({
            "pos": (0.8, 1.85, 3.45), "color": (240, 32, 28),
            "intensity": 2.35 * strobe, "range": 10.5, "kind": "point",
        })
        pools.append({
            "pos": (0.8, 2.1, 2.8), "range": 5.2,
            "color": (232, 32, 28), "hot": (255, 102, 88), "intensity": 1.30 * strobe,
        })
    r.set_lights(lights, cap=4)
    r.set_pools(pools, cap=4)

    (r.surface if use_gl else buf).fill(r.fog)
    r.begin()
    _look.scene(r, "m0_film")
    if use_gl:
        r.char_pop = 0.22
        r.wetness = 0.76
        r.rain_ripples = 0.72
        r.height_fog = (0.032, 0.0, 1.9, r.fog)
        r.volumetrics = 0.26
        r.set_sun_shadow((-0.38, -0.78, -0.45), (0.0, 0.0, 1.5), 14.0, k=0.68, col=(0.02, 0.03, 0.06))

    m = _get_set("yard", _build_yard_set, use_gl)
    r.add_dynamic(m.verts, _dyn(m))

    # Dynamic crimson doorway backlight panel (completely black during blackout!)
    if strobe > 0.02:
        dm = _door_strobe_mesh(strobe)
        r.add_dynamic(dm.verts, _dyn(dm))
        r.add_sprite((2.20, 2.60, 3.82),
                     _fx.glow((244, 34, 30), 0.72, t, seed=20,
                              core=(255, 134, 118), intensity=0.92 * strobe),
                     layer=_fx.FX_LAYER)
        r.add_sprite((0.8, 1.25, 3.45),
                     _fx.haze((212, 38, 34), 2.2, t, seed=23, intensity=0.22 * strobe),
                     layer=_fx.FX_LAYER)

    if sodium > 0.12:
        r.add_sprite((-2.3, 3.98, 1.6),
                     _fx.sodium_lamp(t, seed=21, radius_m=1.45, intensity=0.66 * sodium),
                     layer=_fx.FX_LAYER)
        r.add_sprite((-2.3, 3.76, 1.6),
                     _fx.light_shaft((236, 178, 102), 3.6, 0.34, 1.65, t, seed=22,
                                     intensity=0.10 * sodium),
                     layer=_fx.FX_LAYER)

    # Biribel hurrying out left with Fallow 12 shotgun, pivoting back to stare
    # squarely into the strobing crimson doorway (leaves doorway 100% clear!)
    bh = _hum("biribel")
    walk_u = min(1.0, t / 2050.0)
    b_pos = (0.28 - 2.08 * walk_u, 0.0, 2.55 - 2.65 * walk_u)
    glance = _smooth((t - 1650.0) / 760.0)
    b_yaw = 216.0 - 134.0 * glance
    walking = walk_u < 0.98
    if walking:
        bp = mask_pose(locomotion_pose(2.55, 0.0, sec * 5.2, sprint=0.22), POSES["ready"])
        bp["head_y"] = -36.0 * glance
    else:
        bp = dict(POSES["ready"], head_y=-32.0, head_p=-4.0, twist=-14.0)
    bp = hold_cached(bh, bp, weapon="shotgun", mode="ready", key=("m0_outro_b_sg", walking))
    joints = r.add_humanoid(bh, bp, b_pos, b_yaw, rifle_on=True)
    # Attach matching Fallow 12 pump fore-end to Biribel's rig rifle frame
    rh = joints.get("rhand") if joints else None
    rm = joints.get("rifle_m") if joints else None
    pm = _pump_mesh()
    if rh is not None and rm is not None and pm is not None and pm.faces:
        wv = [tuple(rh[i] + m_apply(rm, v)[i] for i in range(3)) for v in pm.verts]
        r.add_dynamic(wv, _dyn(pm))
    r.add_blob_shadow((b_pos[0], 0.01, b_pos[2]), 0.48, 0.48, strength=0.62)

    # Gaunt pale Witness leaning unnaturally around the doorway jamb — VANISHES
    # across the hard blackout cut (t=2700..3100 ms)!
    if witness_present:
        wh = _hum("witness")
        wp = dict(
            POSES["stand"],
            spine=17.0,
            spine_r=12.0,
            body_r=5.0,
            head_p=11.0,
            head_y=-10.0 + 3.5 * math.sin(sec * 2.4),
            lsh_p=20.0,
            rsh_p=8.0,
            lsh_r=14.0,
            rsh_r=-6.0,
            lel=18.0,
            rel=30.0,
        )
        wh.set_expression("closed")
        r.add_humanoid(wh, wp, (0.42, 0.0, 3.74), 178.0, rifle_on=False)

    # World-space 3D rain streaks (0 CPU sprites)
    if use_gl:
        segs = []
        for i in range(88):
            h = ((i * 53 + int(sec * 40) * 23) % 100) / 100.0
            rx = -5.8 + ((i * 1.37) % 11.8)
            rz = -3.8 + ((i * 2.11) % 7.8)
            ry = 4.6 * (1.0 - h)
            segs.append(((rx + 0.05, ry + 0.32, rz), (rx, max(0.02, ry), rz),
                         (120, 146, 186, 82), 1.0))
        r.add_lines3d(segs, layer=4, depth_test=True)
    else:
        for i in range(36):
            h = ((i * 53 + int(sec * 40) * 23) % 100) / 100.0
            rx = -5.2 + ((i * 1.63) % 10.6)
            rz = -3.4 + ((i * 2.11) % 6.8)
            ry = 4.4 * (1.0 - h)
            r.add_line3d((rx + 0.07, ry + 0.32, rz), (rx, max(0.02, ry), rz), (118, 140, 178), 1, layer=2)

    dim_veil = 185 if blackout else (38 if 3100 < t <= 3220 else 0)
    _flush_band(surface, r, buf, band, lut_name="winter_noir", bloom=0.26, bloom_knee=0.90,
                stamp_text="EXT // BAY 01 - 04:12", crimson=(t >= 3100), t_ms=t,
                dim_veil=dim_veil)


# ── SHOT 3: Bleak Dawn Bay — Emptied Crate, Drag Marks & Tape Cut ────────


def _build_depot_dawn_set(detailed):
    floor_c = tex("concrete", like=(46, 50, 56))
    wall_c = tex("concrete", like=(34, 36, 42))
    steel = tex("steel", like=(32, 35, 40))
    crate_t = tex("crate", like=(74, 60, 44))
    m = Mesh()
    m.add(quad_xz(-5.8, -5.8, 5.8, 4.2, 0.0, floor_c, layer=0, seg=1.0))
    m.add(box(11.6, 3.9, 0.3, wall_c, center=(0.0, 1.95, 3.25)))
    m.add(box(0.3, 3.9, 10.0, wall_c, center=(-4.5, 1.95, -0.75)))
    m.add(box(0.3, 3.9, 10.0, wall_c, center=(4.5, 1.95, -0.75)))
    m.add(box(11.6, 0.25, 10.0, (16, 18, 22), center=(0.0, 3.95, -0.75)))
    for tx in (-2.2, 0.4, 3.0):
        m.add(box(0.24, 0.34, 9.4, steel, center=(tx, 3.65, -0.75)))
    m.add(box(11.2, 0.24, 0.36, (20, 22, 26), center=(0.0, 0.12, 3.20)))

    # High barred clerestory cold blue-grey dawn window on west wall
    m.add(box(0.14, 0.78, 2.5, (142, 166, 196), center=(-4.32, 2.90, 0.8), emissive=True))
    for bz in (0.0, 0.62, 1.24, 1.86):
        m.add(box(0.18, 0.80, 0.06, (20, 22, 26), center=(-4.28, 2.90, bz - 0.1)))

    # Wet puddles catching cold barred dawn reflection
    m.add(quad_xz(-2.6, -1.6, 0.8, 0.4, 0.012, (24, 28, 34), layer=1))

    # Heavier coagulated arterial drag trail & glistening pools around emptied crate
    m.add(_blood_pool(
        -0.48, -0.18, 1.15, 0.78, y=0.018,
        outer=(56, 10, 12), inner=(96, 14, 16),
        drips=(
            (0.95, -0.45, 0.30, 0.20, 26.0),
            (1.22, -0.15, 0.16, 0.12, -18.0),
            (-1.25, -0.52, 0.34, 0.24, 42.0),
            (-0.35, -1.12, 0.28, 0.18, -14.0),
            (0.45, -1.04, 0.20, 0.14, 52.0),
        ),
    ))
    m.add(_blood_pool(
        -2.25, -0.55, 0.78, 0.42, y=0.019,
        outer=(48, 9, 11), inner=(84, 13, 15),
        drips=((-0.62, -0.18, 0.22, 0.16, 18.0), (0.35, 0.28, 0.18, 0.12, -32.0)),
    ))
    m.add(quad_xz(-3.7, -0.48, -0.82, -0.12, 0.020, (78, 13, 15), layer=1))
    m.add(quad_xz(-3.9, -0.90, -0.95, -0.58, 0.020, (66, 12, 14), layer=1))
    m.add(quad_xz(-1.05, -2.70, -0.42, -0.08, 0.020, (84, 14, 16), layer=1))
    m.add(quad_xz(-1.58, -2.65, -1.08, -0.48, 0.020, (68, 12, 14), layer=1))
    m.add(_rot_flat_quad(-0.82, -1.65, 0.36, 1.15, 0.020, -24.0, (72, 12, 14), layer=1))

    # Emptied Manifest 114 crate (hollow, lid knocked aside, blood-splattered rim)
    m.add(box(1.26, 0.24, 0.98, crate_t, center=(-0.45, 0.12, 0.75)))
    m.add(box(0.08, 0.72, 0.98, (54, 42, 30), center=(-1.04, 0.36, 0.75)))
    m.add(box(0.08, 0.72, 0.98, (54, 42, 30), center=(0.14, 0.36, 0.75)))
    m.add(box(1.26, 0.72, 0.08, (54, 42, 30), center=(-0.45, 0.36, 1.20)))
    m.add(box(1.12, 0.18, 0.78, (10, 10, 12), center=(-0.45, 0.26, 0.75)))
    # Organic arterial splatter inside crate back panel & running over front lip
    m.add(_blood_wall_splat(-0.56, 0.50, 1.15, 0.24, 0.14, 2.2, col=(76, 11, 13), drips=4))
    m.add(_blood_wall_splat(-0.18, 0.46, 1.15, 0.14, 0.10, 5.8, col=(64, 10, 12), drips=3))
    m.add(_blood_wall_splat(-0.38, 0.17, 0.255, 0.17, 0.08, 8.1, col=(84, 12, 15), drips=2))
    m.add(_blood_wall_splat(-0.78, 0.15, 0.255, 0.10, 0.06, 3.4, col=(68, 10, 12), drips=2))
    m.add(_blood_blot(-0.52, 0.30, 0.17, 0.06, 0.249, 4.4, col=(92, 13, 15), n=8))
    lid = box(1.28, 0.08, 1.00, (50, 40, 28), center=(0.0, 0.04, 0.0))
    lid.add(_blood_blot(0.24, -0.18, 0.16, 0.11, 0.085, 6.2, col=(74, 11, 13), n=8))
    m.add(lid, rot_y(28.0), (-1.62, 0.0, 1.28))

    # Blood-soaked scattered blank Y-6 service sheets strewn across the wet concrete
    for i, (sx, sz, ang, sw, sd, col, stain) in enumerate((
        (-0.88, -0.18, 22.0, 0.25, 0.33, (176, 168, 148), (0.04, -0.05, 0.072, 0.058, (100, 14, 16))),
        (-0.18, -0.34, -16.0, 0.26, 0.34, (166, 158, 140), (-0.06, 0.04, 0.064, 0.048, (90, 12, 14))),
        (0.32, -0.78, 38.0, 0.24, 0.32, (170, 164, 146), None),
        (-1.42, -1.02, -32.0, 0.25, 0.33, (162, 156, 138), (0.03, 0.06, 0.076, 0.056, (94, 13, 15))),
        (-0.55, -1.42, 12.0, 0.24, 0.32, (174, 166, 148), (-0.04, -0.04, 0.066, 0.060, (104, 14, 17))),
        (0.58, -1.32, -24.0, 0.24, 0.31, (158, 152, 136), None),
        (-2.05, -0.36, 52.0, 0.23, 0.31, (164, 158, 142), (0.05, 0.02, 0.062, 0.050, (86, 12, 14))),
        (-0.12, -1.85, -8.0, 0.25, 0.32, (160, 154, 138), None),
    )):
        m.add(_rot_flat_quad(sx, sz, sw, sd, 0.021, ang, col, layer=1))
        if stain is not None:
            stx, stz, stw, std, scol = stain
            m.add(_blood_blot(sx + stx, sz + stz, stw, std, 0.0225, i * 3.3 + 0.8, col=scol, n=8))

    m.add(W._proc_shelf(-1.4, 2.55))
    m.add(W._proc_shelf(1.1, 2.55))
    # Back-wall arterial cast-off behind shelves & crate
    m.add(_blood_wall_splat(-1.10, 1.35, 3.06, 0.24, 0.14, 1.7, col=(64, 10, 12), drips=3))
    m.add(_blood_wall_splat(-0.08, 1.50, 3.06, 0.18, 0.11, 4.9, col=(68, 11, 13), drips=2))
    for bx, bz in ((-3.1, 1.9), (-2.5, 2.25)):
        bm = W.load_prop_mesh("barrel", target_h=0.92, yaw=12.0, pos=(bx, 0.0, bz)) if detailed else None
        m.add(bm if bm is not None else W._proc_barrel(bx, bz, col=(38, 42, 46)))
    m.add(box(0.95, 0.85, 0.95, crate_t, center=(3.1, 0.425, 2.1)))

    # Real Zarya PK-86 + live CRT desk angled straight toward camera, with
    # organic bloody smear, drips & handprint across its front-left steel corner
    desk = W._proc_desk_workstation((0.0, 0.0, 0.0), detailed=detailed)
    desk.add(_blood_blot(-0.66, -0.28, 0.22, 0.14, 0.822, 1.6, col=(94, 13, 15), n=9))
    desk.add(_blood_blot(-0.46, -0.14, 0.10, 0.07, 0.823, 4.2, col=(72, 10, 12), n=7))
    desk.add(_blood_wall_splat(-0.66, 0.72, -0.465, 0.12, 0.06, 3.1, col=(86, 12, 14), drips=4))
    desk.add(_blood_handprint(-0.74, 0.56, -0.465, scale=0.92, col=(96, 13, 15)))
    m.add(desk, rot_y(37.0), (1.36, 0.0, 0.52))
    return m


def _crt_overlay_mesh(crt_flick):
    """Faint sickly flickering phosphor screen quad aligned to the angled Zarya CRT."""
    m = Mesh()
    g = int(42 + 122 * crt_flick)
    r_c = int(12 + 30 * crt_flick)
    b_c = int(20 + 52 * crt_flick)
    scr = box(0.28, 0.21, 0.018, (r_c, g, b_c), center=(-0.18, 1.27, -0.194), emissive=(crt_flick > 0.25))
    if crt_flick > 0.30:
        bc = (r_c + 24, min(255, g + 44), b_c + 28)
        scr.add(box(0.20, 0.016, 0.010, bc, center=(-0.21, 1.32, -0.204), emissive=True))
        scr.add(box(0.15, 0.016, 0.010, bc, center=(-0.23, 1.27, -0.204), emissive=True))
    m.add(scr, rot_y(37.0), (1.36, 0.0, 0.52))
    return m


def _crt_world_pos():
    pt = m_apply(rot_y(37.0), (-0.18, 1.27, -0.24))
    return (1.36 + pt[0], pt[1], 0.52 + pt[2])


def _apply_vhs_tear(sub, t_ms):
    """Brief deterministic VHS tracking tear + micro-static cut before black."""
    w, h = sub.get_size()
    tick = int(t_ms) // 36
    snap = sub.copy()
    for i in range(6):
        sh = 10 + ((tick * 13 + i * 29) % 24)
        sy = ((tick * 71 + i * 67) % max(1, h - sh))
        dx = (((tick * 37 + i * 53) % 41) - 20) * 2
        if dx != 0:
            sub.blit(snap, (dx, sy), (0, sy, w, sh))
        band_col = (182, 46, 42, 28) if i % 2 == 0 else (164, 174, 184, 24)
        bar = pygame.Surface((w, max(2, sh // 5)), pygame.SRCALPHA)
        bar.fill(band_col)
        sub.blit(bar, (0, sy + sh // 3))


def draw_depot3d(surface, t):
    from ui import kit as _kit
    u = _smooth(t / 3400.0)
    sec = t * 0.001
    r, buf = _renderer("depot")
    use_gl = getattr(r, "backend", "") == "gl"
    band = _band_rect()

    r.fog = (10, 14, 19)
    r.fog_start, r.fog_end = 4.0, 16.0
    r.light = Light(direction=(-0.68, 0.44, -0.28), ambient=0.09, diffuse=0.25,
                    sky=0.07, tint=(0.68, 0.78, 0.92))
    r.light_albedo = True
    r.light_gain = 1.18
    if use_gl:
        r.hdr = True

    eye = (-1.65 + 0.35 * u, 2.08 + 0.16 * u, -3.80 - 0.62 * u)
    tgt = (0.12, 0.40, 0.48)
    r.set_camera(eye, tgt, 50.0)

    crt_flick = 0.62 + 0.28 * math.sin(sec * 21.0)
    if (int(t) // 70) % 9 == 0:
        crt_flick *= 0.35
    crt_p = _crt_world_pos()
    r.set_lights([
        {"pos": (-2.65, 2.75, 0.35), "color": (148, 178, 218),
         "intensity": 2.25, "range": 13.5, "kind": "point"},
        {"pos": (-0.65, 1.65, -0.85), "color": (132, 162, 202),
         "intensity": 0.95, "range": 6.8, "kind": "point"},
        {"pos": (crt_p[0] - 0.15, crt_p[1], crt_p[2] - 0.15), "color": (56, 168, 98),
         "intensity": 0.90 * crt_flick, "range": 4.2, "kind": "point"},
    ], cap=4)
    r.set_pools([
        {"pos": (-0.95, 2.20, -0.35), "range": 5.8,
         "color": (138, 168, 208), "hot": (194, 214, 238), "intensity": 0.96},
        {"pos": (crt_p[0] - 0.10, crt_p[1] - 0.05, crt_p[2] - 0.10), "range": 2.8,
         "color": (48, 154, 88), "hot": (118, 214, 146), "intensity": 0.65 * crt_flick},
    ], cap=4)

    (r.surface if use_gl else buf).fill(r.fog)
    r.begin()
    _look.scene(r, "m0_film")
    if use_gl:
        r.wetness = 0.58
        r.volumetrics = 0.28
        r.height_fog = (0.026, 0.0, 2.0, r.fog)
        r.set_sun_shadow((-0.68, -0.44, -0.28), (0.0, 0.0, 0.5), 10.0, k=0.62, col=(0.03, 0.04, 0.08))

    m = _get_set("depot", _build_depot_dawn_set, use_gl)
    r.add_dynamic(m.verts, _dyn(m))
    cm = _crt_overlay_mesh(crt_flick)
    r.add_dynamic(cm.verts, _dyn(cm))
    r.add_sprite((-3.8, 2.72, 0.8),
                 _fx.light_shaft((148, 178, 218), 3.6, 0.62, 2.3, t, seed=31, intensity=0.16),
                 layer=_fx.FX_LAYER)
    r.add_sprite(crt_p,
                 _fx.glow((56, 168, 98), 0.52, t, seed=32,
                          core=(132, 224, 162), intensity=0.52 * crt_flick),
                 layer=_fx.FX_LAYER)

    _flush_band(surface, r, buf, band, lut_name="winter_noir", bloom=0.22, bloom_knee=0.90,
                stamp_text="REC END // BAY 01 - 06:00", crimson=(t > 2400), t_ms=t)

    if 2400 < t <= 2680:
        _apply_vhs_tear(surface.subsurface(band), t)

    if t > 2580:
        fade_u = _smooth((t - 2580.0) / 480.0)
        veil = pygame.Surface((band.width, band.height), pygame.SRCALPHA)
        veil.fill((4, 4, 6, int(244 * fade_u)))
        surface.blit(veil, (band.x, band.y))
        if t > 2680:
            tf = _kit.font(14, "bold")
            txt = "[ WITNESS UNRECOVERED  //  TAPE 114 ERASED ]"
            ts = tf.render(txt, True, (206, 78, 70))
            tx = WIDTH // 2 - ts.get_width() // 2
            ty = band.centery - ts.get_height() // 2
            surface.blit(ts, (tx, ty))
            if (int(t) // 420) % 2 == 0:
                pygame.draw.rect(surface, (186, 56, 48), (tx + ts.get_width() + 8, ty + 2, 8, ts.get_height() - 4))
            pygame.draw.line(surface, (92, 34, 32), (tx - 18, ty + ts.get_height() + 8),
                             (tx + ts.get_width() + 18, ty + ts.get_height() + 8), 1)
