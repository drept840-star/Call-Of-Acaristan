"""3D weapon finish painter shared by Outfitter, 3D OTS, and FP viewmodels.

Applies spatially aware multi-tone materials, metallic contrast, wood grain,
and custom geometric patterns (e.g. K-9 Vandal diagonal crimson slash, Arctic
splinter, OS-12 woodland tiger-stripe, Redline slide stripe, gold-and-ebony
inlays) while preserving face counts, vertex order, bores, sights, and optics.
"""
from core import appearance

_DEFAULT_GUN_CACHE = {}


def _mix(a, b, t):
    return tuple(max(0, min(255, int(a[i] + (b[i] - a[i]) * t))) for i in range(3))


def _clamp_rgb(c):
    return tuple(max(0, min(255, int(v))) for v in c[:3])


def _lum(c):
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


def _face_geom(verts, idx):
    pts = [verts[i] for i in idx]
    n = float(len(pts))
    cx = sum(p[0] for p in pts) / n
    cy = sum(p[1] for p in pts) / n
    cz = sum(p[2] for p in pts) / n
    ny = 0.0
    if len(pts) >= 3:
        ax, ay, az = pts[1][0] - pts[0][0], pts[1][1] - pts[0][1], pts[1][2] - pts[0][2]
        bx, by, bz = pts[2][0] - pts[0][0], pts[2][1] - pts[0][1], pts[2][2] - pts[0][2]
        nx = ay * bz - az * by
        ny_raw = az * bx - ax * bz
        nz = ax * by - ay * bx
        ln = (nx * nx + ny_raw * ny_raw + nz * nz) ** 0.5
        if ln > 1e-7:
            ny = ny_raw / ln
    return cx, cy, cz, ny


def _shade_dir(col, ny, strength=0.14):
    """Subtle top-bevel highlight / underside depth without washing hues."""
    k = 1.0 + strength * ny
    return _clamp_rgb((col[0] * k, col[1] * k, col[2] * k))


def is_custom_finish(finish_id):
    if not finish_id or finish_id not in appearance.FINISHES:
        return False
    gk = appearance.FINISHES[finish_id]["gun"]
    return finish_id != (appearance.DEFAULT_FINISH_ID % gk)


# ── Per-gun multi-tone finish palettes ──────────────────────────────────

_OS12_STYLES = {
    "os12_woodland": {
        "metal": (62, 78, 50),
        "metal_stripe": (38, 50, 32),
        "cover": (74, 92, 60),
        "dark": (24, 26, 28),
        "can": (28, 30, 32),
        "wood": (128, 76, 38),
        "grip": (48, 34, 24),
        "mag": (32, 36, 30),
        "accent": (118, 126, 98),
    },
    "os12_blued": {
        "metal": (46, 62, 92),
        "cover": (60, 82, 118),
        "dark": (18, 22, 32),
        "can": (24, 30, 44),
        "wood": (68, 44, 30),
        "grip": (28, 24, 26),
        "mag": (30, 38, 54),
        "accent": (146, 168, 202),
    },
    "os12_sandpoly": {
        "metal": (178, 156, 112),
        "cover": (196, 176, 134),
        "dark": (28, 30, 34),
        "can": (26, 28, 32),
        "wood": (166, 144, 102),
        "grip": (132, 112, 78),
        "mag": (152, 132, 92),
        "accent": (92, 82, 64),
    },
    "os12_crimson": {
        "metal": (28, 30, 34),
        "cover": (146, 26, 34),
        "dark": (16, 17, 20),
        "can": (24, 26, 30),
        "wood": (158, 28, 36),
        "grip": (98, 20, 26),
        "mag": (36, 24, 26),
        "accent": (198, 54, 62),
    },
    "os12_goldleaf": {
        "metal": (212, 168, 52),
        "cover": (238, 198, 86),
        "dark": (24, 26, 30),
        "can": (24, 26, 30),
        "wood": (64, 28, 20),
        "grip": (52, 22, 16),
        "mag": (28, 30, 34),
        "accent": (246, 214, 116),
    },
}

_K9_STYLES = {
    "k9_arctic": {
        "upper": (214, 222, 232),
        "splinter": (148, 162, 180),
        "lower": (42, 48, 56),
        "can": (196, 206, 218),
        "grip": (28, 32, 38),
        "mag": (34, 38, 46),
        "optic": (32, 36, 44),
        "bolt": (216, 224, 234),
        "accent": (72, 194, 242),
    },
    "k9_gunmetal": {
        "upper": (96, 104, 116),
        "lower": (46, 52, 60),
        "can": (54, 60, 70),
        "grip": (26, 28, 34),
        "mag": (36, 40, 48),
        "optic": (30, 34, 40),
        "bolt": (204, 212, 224),
        "accent": (224, 164, 54),
    },
    "k9_olivepoly": {
        "upper": (74, 90, 58),
        "lower": (54, 66, 44),
        "can": (30, 32, 34),
        "grip": (132, 114, 78),
        "mag": (34, 36, 34),
        "optic": (32, 36, 32),
        "bolt": (164, 168, 158),
        "accent": (168, 154, 86),
    },
    "k9_vandal": {
        "upper": (24, 26, 32),
        "slash": (196, 28, 42),
        "slash_hi": (236, 60, 74),
        "lower": (18, 20, 24),
        "can": (22, 24, 28),
        "grip": (18, 20, 24),
        "mag": (24, 26, 30),
        "optic": (22, 24, 28),
        "bolt": (176, 182, 192),
        "accent": (228, 44, 58),
    },
    "k9_goldleaf": {
        "upper": (216, 172, 52),
        "lower": (24, 26, 30),
        "can": (22, 24, 28),
        "can_collar": (216, 172, 52),
        "grip": (20, 22, 26),
        "mag": (24, 26, 30),
        "optic": (24, 26, 30),
        "bolt": (244, 212, 108),
        "accent": (246, 214, 114),
    },
}

_PISTOL_STYLES = {
    "pistol_parkerized": {
        "slide": (88, 94, 102),
        "frame": (32, 35, 40),
        "grip": (24, 26, 30),
        "barrel": (136, 142, 150),
        "optic": (132, 240, 164),
    },
    "pistol_stainless": {
        "slide": (206, 214, 224),
        "frame": (26, 28, 32),
        "grip": (20, 22, 26),
        "barrel": (224, 232, 242),
        "optic": (224, 48, 48),
    },
    "pistol_brasso": {
        "slide": (32, 38, 52),
        "frame": (184, 142, 56),
        "grip": (88, 50, 26),
        "barrel": (208, 168, 78),
        "optic": (232, 188, 86),
    },
    "pistol_redline": {
        "slide": (164, 24, 34),
        "stripe": (236, 236, 240),
        "frame": (22, 24, 28),
        "grip": (18, 20, 24),
        "barrel": (46, 50, 58),
        "optic": (255, 68, 68),
    },
    "pistol_goldleaf": {
        "slide": (220, 174, 52),
        "frame": (24, 26, 30),
        "grip": (224, 214, 194),
        "barrel": (242, 206, 98),
        "optic": (255, 224, 108),
    },
}

_SHOTGUN_STYLES = {
    "shotgun_parkerized": {
        "receiver": (102, 110, 120),
        "barrel": (86, 94, 104),
        "dark": (40, 44, 50),
        "wood": (134, 82, 44),
        "grain": (76, 44, 24),
        "bolt": (166, 174, 184),
        "bead": (232, 188, 86),
    },
    "shotgun_synthetic": {
        "receiver": (68, 76, 86),
        "barrel": (54, 62, 72),
        "dark": (24, 27, 32),
        "wood": (34, 38, 44),
        "grain": (18, 20, 24),
        "bolt": (132, 140, 152),
        "bead": (255, 92, 42),
    },
    "shotgun_birch": {
        "receiver": (38, 44, 54),
        "barrel": (30, 35, 44),
        "dark": (18, 20, 24),
        "wood": (204, 172, 120),
        "grain": (146, 114, 72),
        "bolt": (144, 152, 164),
        "bead": (220, 182, 92),
    },
    "shotgun_crimson": {
        "receiver": (42, 46, 54),
        "barrel": (34, 38, 46),
        "dark": (20, 22, 26),
        "wood": (142, 28, 34),
        "grain": (78, 14, 18),
        "bolt": (188, 156, 74),
        "bead": (242, 196, 84),
    },
    "shotgun_goldleaf": {
        "receiver": (218, 174, 52),
        "barrel": (28, 32, 40),
        "dark": (20, 22, 26),
        "wood": (92, 50, 28),
        "grain": (54, 28, 14),
        "bolt": (246, 214, 112),
        "bead": (255, 222, 108),
    },
}


def _paint_os12(col, cx, cy, cz, ny, finish_id, part_hint):
    st = _OS12_STYLES.get(finish_id)
    if st is None:
        return col
    if part_hint == "os12_mag":
        c = st["mag"]
        if finish_id == "os12_goldleaf" and cy < -0.10:
            c = st["accent"]
        return _shade_dir(c, ny)

    # Skeleton stock rubber buttpad stays matte black
    if cz <= -0.352:
        return _shade_dir((20, 21, 24), ny)
    # Skeleton stock bars
    if cz < -0.09:
        c = st["metal"] if finish_id in ("os12_goldleaf", "os12_blued", "os12_woodland") else st["dark"]
        return _shade_dir(c, ny)
    # Pistol grip
    if cy < -0.04 and cz < 0.065:
        return _shade_dir(st["grip"], ny)
    # Magazine inside full os12_mesh
    if cy < -0.04 and cz >= 0.065:
        c = st["mag"]
        if finish_id == "os12_goldleaf" and cy < -0.17:
            c = st["accent"]
        return _shade_dir(c, ny)
    # Right-side selector lever
    if cx > 0.024 and -0.02 <= cz <= 0.14:
        return _shade_dir(st["accent"], ny)
    # Handguard + gas tube
    if 0.21 <= cz <= 0.368:
        if cy >= 0.018:
            return _shade_dir(st["dark"], ny)
        return _shade_dir(st["wood"], ny)
    # Muzzle suppressor can & collar rings
    if cz > 0.368:
        if 0.478 <= cz <= 0.502 or cz >= 0.625:
            return _shade_dir(st["accent"] if finish_id == "os12_goldleaf" else st["metal"], ny)
        if cz > 0.48:
            return _shade_dir(st["can"], ny)
        return _shade_dir(st["dark"], ny)
    # Receiver & ribbed dust cover
    if cy > 0.026 and cz < 0.185:
        c = st["cover"]
        if finish_id == "os12_woodland" and int((cz + 0.12) * 26.0) % 2 == 0:
            c = st["metal_stripe"]
        return _shade_dir(c, ny)
    c = st["metal"]
    if finish_id == "os12_woodland" and ((int((cz + cy) * 28.0)) % 3 == 0):
        c = st["metal_stripe"]
    return _shade_dir(c, ny)


def _paint_k9(col, cx, cy, cz, ny, finish_id):
    st = _K9_STYLES.get(finish_id)
    if st is None:
        return col
    # Preserve dark inner recesses / bore
    if max(col) <= 22 and (col[2] - col[0]) < 12:
        return _shade_dir((14, 16, 20), ny, 0.06)
    # Signature blue charging handle / accent tabs in K93D
    if (col[2] - col[0]) > 45 and col[2] > 140:
        return _shade_dir(st["accent"], ny)
    # Holo optic housing at top (y > 0.215)
    if cy > 0.215:
        if _lum(col) < 35:
            return _shade_dir((16, 18, 22), ny)
        return _shade_dir(st["optic"], ny)
    # Exposed steel bolt in ejection port
    if _lum(col) > 175 and cx > 0.012 and 0.11 <= cz <= 0.23 and 0.14 <= cy <= 0.205:
        return _shade_dir(st["bolt"], ny)
    # Suppressor forward of handguard (cz > 0.31)
    if cz > 0.31:
        if finish_id == "k9_goldleaf" and 0.31 < cz <= 0.355:
            return _shade_dir(st["can_collar"], ny)
        if finish_id == "k9_vandal":
            u = 0.72 * cz - 1.15 * cy
            if 0.04 <= u <= 0.115:
                return _shade_dir(st["slash"], ny)
        return _shade_dir(st["can"], ny)
    # Pistol grip
    if cy < 0.082 and cz < 0.095:
        return _shade_dir(st["grip"], ny)
    # Magazine
    if cy < 0.090 and 0.15 <= cz <= 0.31:
        if finish_id in ("k9_goldleaf", "k9_vandal") and cy < -0.055:
            return _shade_dir(st["accent"], ny)
        return _shade_dir(st["mag"], ny)
    # Lower frame / trigger guard
    if cy < 0.125:
        return _shade_dir(st["lower"], ny)
    # Upper receiver & folding stock
    if finish_id == "k9_vandal":
        # Bold diagonal crimson slash across receiver & upper shroud
        u = 0.72 * cz - 1.15 * cy
        if -0.055 <= u <= 0.035:
            return _shade_dir(st["slash_hi"] if ny > 0.2 else st["slash"], ny)
        if -0.085 <= u < -0.055:
            return _shade_dir(st["slash"], ny)
        return _shade_dir(st["upper"], ny)
    if finish_id == "k9_arctic":
        # Crisp arctic splinter geometry across upper receiver
        band = int((cz * 14.0 + cy * 18.0 + abs(cx) * 10.0)) % 4
        c = st["splinter"] if band == 1 else st["upper"]
        return _shade_dir(c, ny)
    return _shade_dir(st["upper"], ny)


def _paint_pistol(col, cx, cy, cz, ny, finish_id):
    st = _PISTOL_STYLES.get(finish_id)
    if st is None:
        return col
    # Preserve bore / deep trigger slot
    if max(col) <= 15 and cz > 0.14:
        return (8, 8, 10)
    # Preserve / upgrade white or red sight dots
    if _lum(col) > 185 or (col[0] > 140 and col[1] < 65):
        return st["optic"]
    # Slide vs barrel vs grip vs frame by exact gun-space coords
    if cy >= 0.036:
        # Exposed barrel tip or ejection port hood
        if cz >= 0.172 or (abs(cx) < 0.0085 and 0.052 <= cz <= 0.095 and cy >= 0.048):
            return _shade_dir(st["barrel"], ny)
        # Redline white serration stripe across rear slide
        if finish_id == "pistol_redline" and (0.004 <= cz <= 0.022 or -0.022 <= cz <= -0.012):
            return _shade_dir(st["stripe"], ny)
        return _shade_dir(st["slide"], ny)
    # Grip side panels & backstrap
    if cy < 0.016 and (abs(cx) > 0.0115 or cz < -0.014 or cz > 0.014):
        return _shade_dir(st["grip"], ny)
    # Trigger blade accent on goldleaf
    if finish_id == "pistol_goldleaf" and 0.025 <= cz <= 0.055 and 0.0 <= cy <= 0.032:
        return _shade_dir(st["slide"], ny)
    return _shade_dir(st["frame"], ny)


def _paint_shotgun(col, cx, cy, cz, ny, finish_id, part_hint):
    st = _SHOTGUN_STYLES.get(finish_id)
    if st is None:
        return col
    if part_hint == "shotgun_pump":
        # Alternating ribbed grain on sliding pump fore-end
        rib = int(round((cz + 0.085) * 42.0)) % 2 == 0
        return _shade_dir(st["grain"] if rib else st["wood"], ny)
    # Front bead sight
    if cy > 0.105 and cz > 0.65:
        return st["bead"]
    # Dark bore
    if max(col) <= 16 and cz > 0.66:
        return (8, 9, 12)
    # Rubber recoil buttpad
    if cz <= -0.388:
        return _shade_dir((20, 22, 26), ny)
    # Stock (behind receiver)
    if cz < 0.0:
        is_underside = ny < -0.25 or col == (77, 46, 28)
        c = st["grain"] if (is_underside or int((cz + 0.4) * 18.0) % 5 == 0) else st["wood"]
        return _shade_dir(c, ny)
    # Baked pump fore-end (z 0.23..0.43, wider than barrels)
    if 0.23 <= cz <= 0.43 and (abs(cx) > 0.020 or cy < 0.034):
        rib = int(round((cz - 0.23) * 42.0)) % 2 == 0
        return _shade_dir(st["grain"] if rib else st["wood"], ny)
    # Trigger & trigger guard
    if cy < 0.026 and 0.0 <= cz <= 0.09:
        c = st["bolt"] if abs(cz - 0.040) < 0.012 else st["dark"]
        return _shade_dir(c, ny)
    # Receiver ejection port / bolt / side loading gate
    if cz < 0.19:
        if cx > 0.026 and cy > 0.062:
            return _shade_dir(st["dark"], ny)
        if cx > 0.030 and cy <= 0.062:
            return _shade_dir(st["bolt"], ny)
        return _shade_dir(st["receiver"], ny)
    # Octagon barrels & mag tube
    if cy < 0.068:
        return _shade_dir(st["dark"] if finish_id == "shotgun_goldleaf" else _mix(st["barrel"], st["dark"], 0.35), ny)
    return _shade_dir(st["barrel"], ny)


def paint_weapon(mesh, rig, finish_id, part_hint=None):
    """Return a newly coloured copy of ``mesh`` for ``(rig, finish_id)``."""
    if not is_custom_finish(finish_id):
        return mesh
    from engine3d import Mesh
    verts = list(mesh.verts)
    faces = []
    for f in mesh.faces:
        idx = f[0]
        col = tuple(int(c) for c in f[1][:3])
        cx, cy, cz, ny = _face_geom(verts, idx)
        if rig == "os12":
            ncol = _paint_os12(col, cx, cy, cz, ny, finish_id, part_hint)
        elif rig == "k9_smg":
            ncol = _paint_k9(col, cx, cy, cz, ny, finish_id)
        elif rig == "pistol":
            ncol = _paint_pistol(col, cx, cy, cz, ny, finish_id)
        elif rig == "shotgun":
            ncol = _paint_shotgun(col, cx, cy, cz, ny, finish_id, part_hint)
        else:
            ncol = col
        faces.append((idx, ncol) + tuple(f[2:]))
    out = Mesh()
    out.verts = verts
    out.faces = faces
    return out
