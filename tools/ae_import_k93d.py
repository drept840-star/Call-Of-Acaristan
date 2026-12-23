#!/usr/bin/env python3
"""AE IMPORT K93D - the first authored 3D weapon asset (assets/3D/K93D.glb).

    python tools/ae_import_k93d.py [--cell 0.0005] [--scale 1.28]

Unlike tools/ae_import_mesh.py this importer understands a multi-node GLB:
node matrices/TRS are applied, embedded base-colour textures (when present) or
PBR material factors are converted to house tones, and the merged gun is
vertex-clustered into the ae.mesh/1 budget the renderers can afford.

Output: src/game/content/meshes/k93d.mesh.json
    verts/faces  ae.mesh/1
    meta         muzzle/sight/grip/fore/guard/butt/port/magwell points and the
                 magazine face group, in gun space (+z muzzle, +y up, +x right,
                 origin at the trigger).
"""
import argparse
import io
import json
import os
import struct

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets", "3D", "K93D.glb")
OUT = os.path.join(ROOT, "src", "game", "content", "meshes", "k93d.mesh.json")

# Material name -> (house sRGB tone, texture detail contrast, per-face grain).
# Tints stay faithful to the authored GLB PBR factors while keeping dark rubber
# and gunmetal readable in night scenes and light alloy below HDR bloom clip.
MATERIAL_STYLES = {
    "Mat_UpperReceiver":  ((204, 212, 224), 0.50, 0.05),
    "Mat_DarkRecess":     ((14, 16, 20),    0.30, 0.03),
    "Mat_SteelBolt":      ((196, 206, 220), 0.50, 0.05),
    "Mat_TacticalMetal":  ((64, 74, 88),    0.55, 0.06),
    "Mat_Accent":         ((22, 168, 236),  0.30, 0.04),
    "Mat_GripRubber":     ((38, 44, 54),    0.60, 0.08),
    "Mat_GunmetalBarrel": ((46, 54, 66),    0.55, 0.06),
    "Mat_LowerPolymer":   ((86, 98, 114),   0.65, 0.07),
    "Mat_OpticHousing":   ((194, 204, 216), 0.50, 0.05),
}
SKIP_MATERIALS = frozenset({
    "Holographic_Reticle_Lens",
    "Mat_OpticLens",
    "Mat_OpticReticle",
})

# Legacy index-keyed table (kept for compatibility if an older textured GLB is imported).
MATERIALS = {
    0: ((104, 110, 124), 0.60),   # Upper_Anodized_Alloy (brushed metal)
    1: ((48, 52, 62), 0.50),      # Nitride_Barrel_Steel
    2: ((126, 134, 148), 0.55),   # Machined_Titanium_Accent
    3: ((44, 48, 54), 1.25),      # Lower_Carbon_Polymer (weave)
    4: ((90, 94, 104), 1.10),     # Magazine_Molded_Polymer
    5: ((64, 52, 40), 0.55),      # Stippled_Overmold_Grip
    6: ((80, 240, 130), 0.0),     # Green_Laser_Diode
    7: ((18, 92, 112), 0.65),     # Holographic_Reticle_Lens
}

I4 = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]


def _gltf(path):
    with open(path, "rb") as fh:
        raw = fh.read()
    if raw[:4] != b"glTF":
        raise SystemExit("AE IMPORT K93D: FAIL (not a GLB)")
    ln, _ = struct.unpack_from("<II", raw, 12)
    g = json.loads(raw[20:20 + ln])
    off = 20 + ln
    lnb, _ = struct.unpack_from("<II", raw, off)
    return g, raw[off + 8:off + 8 + lnb]


def _acc(g, binbuf, i):
    a = g["accessors"][i]
    v = g["bufferViews"][a["bufferView"]]
    off = v.get("byteOffset", 0) + a.get("byteOffset", 0)
    n, ct = a["count"], a["componentType"]
    fmt, size = {5126: ("f", 4), 5125: ("I", 4), 5123: ("H", 2), 5121: ("B", 1)}[ct]
    ncomp = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
    stride = v.get("byteStride") or size * ncomp
    return [struct.unpack_from("<" + fmt * ncomp, binbuf, off + k * stride)
            for k in range(n)]


def _mul(a, b):
    out = [0.0] * 16
    for c in range(4):
        for r in range(4):
            out[c * 4 + r] = sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4))
    return out


def _trs(nd):
    t = nd.get("translation", [0, 0, 0])
    q = nd.get("rotation", [0, 0, 0, 1])
    s = nd.get("scale", [1, 1, 1])
    x, y, z, w = q
    r = [1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w), 0,
         2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w), 0,
         2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y), 0,
         0, 0, 0, 1]
    sm = [s[0], 0, 0, 0, 0, s[1], 0, 0, 0, 0, s[2], 0, 0, 0, 0, 1]
    tm = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, t[0], t[1], t[2], 1]
    return _mul(tm, _mul(r, sm))


def _xf(m, p):
    x, y, z = p
    return (m[0] * x + m[4] * y + m[8] * z + m[12],
            m[1] * x + m[5] * y + m[9] * z + m[13],
            m[2] * x + m[6] * y + m[10] * z + m[14])


def _textures(g, binbuf):
    """Decode embedded images -> (w, h, rows of RGB, mean luma) or None."""
    try:
        import numpy as np
        from PIL import Image
    except Exception:
        return {}
    out = {}
    for i, img in enumerate(g.get("images", [])):
        bv = g["bufferViews"][img["bufferView"]]
        off = bv.get("byteOffset", 0)
        data = binbuf[off:off + bv["byteLength"]]
        im = Image.open(io.BytesIO(data)).convert("RGBA")
        a = np.asarray(im, dtype=np.float32)
        lum = 0.299 * a[:, :, 0] + 0.587 * a[:, :, 1] + 0.114 * a[:, :, 2]
        mask = a[:, :, 3] > 16
        mean = float(lum[mask].mean()) if mask.any() else float(lum.mean())
        out[i] = (im.width, im.height, a[:, :, :3].astype(np.uint8), max(1.0, mean))
    return out


_FOCUS_NAMES = frozenset({
    "Optic_Reflex_Glass", "Curved_Trigger",
    "Trigger", "Holo_OpticalLens", "Comp_Bore",
    "PistolGrip_Core", "StubbyForegrip", "Stock_RubberPad",
    "EjectionPort_Recess", "Handguard_Shroud", "Magazine_Body",
})


def _scan(g, binbuf):
    """World-space triangles: (points, material, group, uv_rgb_hint)."""
    verts, tris = [], []
    focus = {}

    def walk(ni, m):
        nd = g["nodes"][ni]
        if "matrix" in nd:
            m = _mul(m, nd["matrix"])
        elif any(k in nd for k in ("translation", "rotation", "scale")):
            m = _mul(m, _trs(nd))
        name = nd.get("name", "")
        if "mesh" in nd:
            for pr in g["meshes"][nd["mesh"]]["primitives"]:
                base = len(verts)
                pos = _acc(g, binbuf, pr["attributes"]["POSITION"])
                world = [_xf(m, p) for p in pos]
                if name == "Holo_InnerBezel" and world:
                    # Inset the inner dark bezel slightly away from the outer
                    # Holo_ArmoredHood inner wall (coplanar in the source GLB,
                    # which causes OpenGL Z-fighting moire at oblique angles).
                    cx = (min(p[0] for p in world) + max(p[0] for p in world)) * 0.5
                    cy = (min(p[1] for p in world) + max(p[1] for p in world)) * 0.5
                    world = [(cx + (p[0] - cx) * 0.90,
                              cy + (p[1] - cy) * 0.90, p[2]) for p in world]
                verts.extend(world)
                idx = (_acc(g, binbuf, pr["indices"]) if "indices" in pr
                       else [(k,) for k in range(len(pos))])
                uv = None
                if "TEXCOORD_0" in pr["attributes"]:
                    uv = _acc(g, binbuf, pr["attributes"]["TEXCOORD_0"])
                if name.startswith("Magazine"):
                    group = 1
                elif name.startswith("ChargingHandle"):
                    group = 2
                else:
                    group = 0
                if name in _FOCUS_NAMES or name.startswith("Suppressor"):
                    xs = [p[0] for p in world]; ys = [p[1] for p in world]
                    zs = [p[2] for p in world]
                    focus.setdefault(name, []).append(
                        ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2,
                         (min(zs) + max(zs)) / 2, max(zs),
                         max(xs) - min(xs), max(ys) - min(ys)))
                for k in range(0, len(idx) - 2, 3):
                    a, b, c = idx[k][0], idx[k + 1][0], idx[k + 2][0]
                    u = None
                    if uv is not None and max(a, b, c) < len(uv):
                        u = ((uv[a][0] + uv[b][0] + uv[c][0]) / 3,
                             (uv[a][1] + uv[b][1] + uv[c][1]) / 3)
                    tris.append(((base + a, base + b, base + c),
                                 pr.get("material", 0), group, u))
        for ch in nd.get("children", []):
            walk(ch, m)

    for ni in g["scenes"][0]["nodes"]:
        walk(ni, I4)
    return verts, tris, focus


def _lin_to_srgb(c):
    if c <= 0.0031308:
        v = 12.92 * c
    else:
        v = 1.055 * (c ** (1.0 / 2.4)) - 0.055
    return int(round(max(0.0, min(1.0, v)) * 255))


def _face_colour(g, tex, mat_id, uv):
    mats = g.get("materials", [])
    mat = mats[mat_id] if 0 <= mat_id < len(mats) else {}
    mname = mat.get("name", "")
    pbr = mat.get("pbrMetallicRoughness", {})
    if mname in MATERIAL_STYLES:
        tint, contrast, _ = MATERIAL_STYLES[mname]
    elif "baseColorFactor" in pbr and pbr.get("baseColorTexture") is None:
        bcf = pbr["baseColorFactor"]
        tint = tuple(_lin_to_srgb(c) for c in bcf[:3])
        contrast = 0.5
    else:
        tint, contrast = MATERIALS.get(mat_id, ((110, 110, 110), 0.6))
    texref = pbr.get("baseColorTexture")
    if texref is None or uv is None:
        return tint
    src = g.get("textures", [])[texref["index"]].get("source")
    img = tex.get(src)
    if img is None:
        return tint
    w, h, px, mean = img
    tf = texref.get("extensions", {}).get("KHR_texture_transform", {})
    scale = tf.get("scale", [1.0, 1.0])
    off = tf.get("offset", [0.0, 0.0])
    u = (uv[0] * scale[0] + off[0]) % 1.0
    v = (uv[1] * scale[1] + off[1]) % 1.0
    x = min(w - 1, max(0, int(u * w)))
    y = min(h - 1, max(0, int(v * h)))
    r, gg, b = (float(px[y, x, 0]), float(px[y, x, 1]), float(px[y, x, 2]))
    lum = 0.299 * r + 0.587 * gg + 0.114 * b
    k = 1.0 + (lum / mean - 1.0) * contrast
    k = max(0.55, min(1.45, k))
    return tuple(min(255, max(0, int(c * k))) for c in tint)


def _cluster(verts, tris, cell):
    keymap, reps, remap = {}, [], []
    for v in verts:
        key = (round(v[0] / cell), round(v[1] / cell), round(v[2] / cell))
        i = keymap.get(key)
        if i is None:
            i = len(reps)
            keymap[key] = i
            reps.append([0.0, 0.0, 0.0, 0])
        r = reps[i]
        r[0] += v[0]; r[1] += v[1]; r[2] += v[2]; r[3] += 1
        remap.append(i)
    out = [tuple(c / r[3] for c in r[:3]) for r in reps]
    faces, seen = [], set()
    for (idx, mat, group, uv, col) in tris:
        a, b, c = remap[idx[0]], remap[idx[1]], remap[idx[2]]
        if a == b or b == c or a == c:
            continue
        key = tuple(sorted((a, b, c)))
        if key in seen:
            continue
        seen.add(key)
        faces.append(([a, b, c], list(col), group))
    return out, faces


def _export_reticle(g, tex):
    """Save the holo-sight reticle as a transparent 128x128 RGBA sprite."""
    try:
        import numpy as np
        from PIL import Image
    except Exception:
        return None
    out = os.path.join(ROOT, "assets", "3D", "K93D_reticle.png")
    mat = next((m for m in g.get("materials", [])
                if m.get("name") == "Holographic_Reticle_Lens"), None)
    if mat is not None:
        ref = mat.get("pbrMetallicRoughness", {}).get("baseColorTexture")
        if ref is not None:
            src = g.get("textures", [])[ref["index"]].get("source")
            img = tex.get(src)
            if img is not None:
                _w, _h, px, _mean = img
                lum = 0.299 * px[:, :, 0] + 0.587 * px[:, :, 1] + 0.114 * px[:, :, 2]
                alpha = np.clip((lum - 58.0) * 2.2, 0, 255).astype(np.uint8)
                rgba = np.dstack([px, alpha])
                Image.fromarray(rgba, "RGBA").resize((128, 128), Image.LANCZOS).save(out)
                return out

    # Procedural holographic reticle matching Mat_OpticReticle (red ring +
    # center dot + 4 cardinal ticks with soft emissive bloom on alpha).
    rmat = next((m for m in g.get("materials", [])
                 if m.get("name") == "Mat_OpticReticle"), None)
    if rmat is not None:
        bcf = rmat.get("pbrMetallicRoughness", {}).get("baseColorFactor", [1.0, 0.02, 0.04, 1.0])
        base_rgb = np.array([_lin_to_srgb(c) for c in bcf[:3]], dtype=np.float32)
    else:
        base_rgb = np.array([255.0, 32.0, 46.0], dtype=np.float32)
    core_rgb = np.clip(base_rgb * 0.65 + 255.0 * 0.35, 0, 255)

    n = 128
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    dx = xx - (n - 1) * 0.5
    dy = yy - (n - 1) * 0.5
    r = np.hypot(dx, dy)

    # Outer ring at r=24 px (matches GLB Reticle_OuterRing inside Holo_OpticalLens),
    # 4 cardinal ticks at 21..33 px, and a crisp center dot at r=3.2 px.
    d_ring = np.abs(r - 24.0)
    d_dot = np.maximum(0.0, r - 2.6)
    in_v = (np.abs(dy) >= 21.0) & (np.abs(dy) <= 33.0)
    in_h = (np.abs(dx) >= 21.0) & (np.abs(dx) <= 33.0)
    d_tick = np.full_like(r, 99.0)
    d_tick = np.where(in_v, np.minimum(d_tick, np.abs(dx)), d_tick)
    d_tick = np.where(in_h, np.minimum(d_tick, np.abs(dy)), d_tick)
    # Soft caps for tick endpoints
    for tx, ty in ((0, -21), (0, -33), (0, 21), (0, 33),
                   (-21, 0), (-33, 0), (21, 0), (33, 0)):
        d_tick = np.minimum(d_tick, np.hypot(dx - tx, dy - ty))

    d_all = np.minimum(np.minimum(d_ring, d_dot), d_tick)
    sharp = np.clip(1.0 - (d_all - 1.1) / 1.4, 0.0, 1.0)
    glow = np.exp(-0.5 * (d_all / 4.2) ** 2) * 0.52
    intensity = np.clip(np.maximum(sharp, glow), 0.0, 1.0)
    hot = np.clip(1.0 - d_all / 1.8, 0.0, 1.0)

    rgb = base_rgb[None, None, :] * (1.0 - hot[:, :, None]) + core_rgb[None, None, :] * hot[:, :, None]
    alpha = np.clip(intensity * 255.0, 0, 255).astype(np.uint8)
    rgba = np.dstack([np.clip(rgb, 0, 255).astype(np.uint8), alpha])
    Image.fromarray(rgba, "RGBA").save(out)
    return out


def _cluster_by_group(verts, tris, cell):
    """Cluster static body, magazine, and charging handle separately so
    animated parts never stretch vertices shared with the receiver."""
    groups = sorted({t[2] for t in tris})
    out_v, out_f = [], []
    for gid in groups:
        sub = [t for t in tris if t[2] == gid]
        if not sub:
            continue
        vg, fg = _cluster(verts, sub, cell)
        off = len(out_v)
        out_v.extend(vg)
        for f in fg:
            out_f.append(([i + off for i in f[0]], f[1], f[2]))
    return out_v, out_f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cell", type=float, default=0.0005,
                    help="vertex-cluster cell in metres (default 0.5 mm)")
    ap.add_argument("--scale", type=float, default=1.28)
    args = ap.parse_args()

    g, binbuf = _gltf(SRC)
    tex = _textures(g, binbuf)
    verts, tris0, focus = _scan(g, binbuf)
    mats = g.get("materials", [])
    mat_names = [m.get("name", "") for m in mats]

    trigger = (focus.get("Trigger") or focus.get("Curved_Trigger") or [(0, 0, 0, 0, 0, 0)])[0]
    glass = (focus.get("Holo_OpticalLens") or focus.get("Optic_Reflex_Glass") or [(0, 0.12, 0, 0, 0.031, 0.039)])[0]
    z0, y0 = trigger[2], trigger[1]

    # Detect barrel direction: VX9_LowPoly_SMG faces -Z in glTF (Comp_Bore at -Z,
    # Stock_RubberPad at +Z), whereas engine3d gun space is +Z forward, +Y up,
    # +X shooter's right. Mirroring Z keeps +X right (ejection port right,
    # charging handle left); triangle winding is flipped to preserve outward normals.
    bore = (focus.get("Comp_Bore") or focus.get("Suppressor") or [None])[0]
    flip_z = bool(bore is not None and bore[2] < z0)

    def to_gun(p):
        z = -(p[2] - z0) if flip_z else (p[2] - z0)
        return (p[0] * args.scale, (p[1] - y0) * args.scale, z * args.scale)

    verts = [to_gun(v) for v in verts]
    legacy_grain = {0: 0.09, 1: 0.06, 2: 0.09, 3: 0.16, 4: 0.14, 5: 0.20}
    tris = []
    for idx, mat, group, uv in tris0:
        mname = mat_names[mat] if 0 <= mat < len(mat_names) else ""
        if mname in SKIP_MATERIALS or (not mname and mat == 7):
            continue
        if flip_z:
            idx = (idx[0], idx[2], idx[1])
        col = _face_colour(g, tex, mat, uv)
        a, b, c = verts[idx[0]], verts[idx[1]], verts[idx[2]]
        h = (round((a[0] + b[0] + c[0]) * 5000) * 374761393
             + round((a[1] + b[1] + c[1]) * 5000) * 668265263
             + round((a[2] + b[2] + c[2]) * 5000) * 2147483647) & 0xFFFFFFFF
        h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
        h ^= h >> 16
        if mname in MATERIAL_STYLES:
            gr = MATERIAL_STYLES[mname][2]
            k = 0.97 + 0.06 * ((h & 0xFFFF) / 65535.0)
        else:
            gr = legacy_grain.get(mat, 0.08)
            k = 0.94 + 0.12 * ((h & 0xFFFF) / 65535.0)
        k *= 1.0 + gr * ((((h >> 16) & 0xFFFF) / 65535.0) * 2 - 1)
        col = tuple(min(255, max(0, int(v * k))) for v in col)
        tris.append((idx, mat, group, uv, col))

    out_v, out_f = _cluster_by_group(verts, tris, args.cell)
    mag = [i for i, f in enumerate(out_f) if f[2] == 1]
    bolt = [i for i, f in enumerate(out_f) if f[2] == 2]
    zmax = max(v[2] for v in out_v)
    zmin = min(v[2] for v in out_v)
    near = [v for v in out_v if v[2] > zmax - 0.004]
    muzzle = [0.0, sum(v[1] for v in near) / len(near), zmax]
    sight = list(to_gun((glass[0], glass[1], glass[2])))
    glass_size = [glass[4] * args.scale, glass[5] * args.scale]

    def _pt(name, default, dx=0.0, dy=0.0, dz=0.0):
        ent = focus.get(name)
        if not ent:
            return default
        cx, cy, cz = ent[0][0], ent[0][1], ent[0][2]
        gx, gy, gz = to_gun((cx, cy, cz))
        return [round(gx + dx, 4), round(gy + dy, 4), round(gz + dz, 4)]

    grip = _pt("PistolGrip_Core", [0.0, -0.078, -0.112], dy=-0.012, dz=0.006)
    fore = _pt("StubbyForegrip", [0.0, -0.012, 0.238], dy=-0.010)
    guard = _pt("Handguard_Shroud", [0.0, 0.042, 0.162], dy=-0.044, dz=-0.072)
    butt = _pt("Stock_RubberPad", [0.0, 0.0, round(zmin, 4)])
    butt[2] = round(zmin, 4)
    port = _pt("EjectionPort_Recess", [0.032, 0.093, 0.049], dx=0.004)
    magwell = _pt("Magazine_Body", [0.0, -0.135, 0.125])

    reticle = _export_reticle(g, tex)

    data = {
        "schema": "ae.mesh/1",
        "id": "k93d",
        "verts": [[round(c, 5) for c in v] for v in out_v],
        "faces": [[f[0], f[1]] for f in out_f],
        "tris": len(out_f),
        "source": os.path.basename(SRC),
        "meta": {
            "scale": args.scale,
            "cell_m": args.cell,
            "muzzle": [round(c, 5) for c in muzzle],
            "sight": [round(c, 5) for c in sight],
            "glass_size": [round(c, 5) for c in glass_size],
            "grip": grip,
            "fore": fore,
            "guard": guard,
            "butt": butt,
            "port": port,
            "magwell": magwell,
            "mag_faces": mag,
            "bolt_faces": bolt,
            "raw_tris": len(tris0),
        },
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, separators=(",", ":"))
        fh.write("\n")
    print("AE IMPORT K93D: %d raw tris -> %d faces / %d verts  (cell %.4f, scale %.2f, flip_z=%s)"
          % (len(tris0), len(out_f), len(out_v), args.cell, args.scale, flip_z))
    print("  muzzle", [round(c, 3) for c in muzzle],
          " sight", [round(c, 3) for c in sight],
          " mag faces", len(mag), " bolt faces", len(bolt))
    print("  grip", grip, " fore", fore, " guard", guard, " butt", butt)
    print("  port", port, " magwell", magwell)
    if reticle:
        print("  reticle", os.path.relpath(reticle, ROOT))
    print("  ->", os.path.relpath(OUT, ROOT))


if __name__ == "__main__":
    main()
