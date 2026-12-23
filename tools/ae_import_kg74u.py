#!/usr/bin/env python3
"""AE IMPORT KG74U - AKS-74U compact carbine (assets/3D/kg74u.glb).

    python tools/ae_import_kg74u.py [--cell 0.0012] [--length 0.730]

Reuses the GLB reader of tools/ae_import_k93d.py. In kg74u.glb, +x is muzzle,
+y is up, and +z is the right side (charging handle / selector). Mapping
(z, y, x) into engine3d gun space (+x right, +y up, +z muzzle) has det = -1,
so triangle winding is flipped to keep every outward normal intact.

Output: src/game/content/meshes/kg74u.mesh.json
    meta  muzzle, butt, guard, fore, grip, sight and front_sight in gun space;
          butt/guard/fore/grip are mirrored in engine3d.hold GRIPS["kg74u"].
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ae_import_k93d as K  # noqa: E402

ROOT = K.ROOT
SRC = os.path.join(ROOT, "assets", "3D", "kg74u.glb")
OUT = os.path.join(ROOT, "src", "game", "content", "meshes", "kg74u.mesh.json")

LEN_M = 0.730  # real unfolded AKS-74U length (m)

# Fallback sRGB tones matching kg74u.glb materials in case baseColorFactor is absent.
FALLBACK_COLOURS = {
    "dark_gunmetal": (45, 49, 56),
    "dark_steel": (33, 36, 42),
    "bore_void": (11, 12, 15),
    "bolt_steel": (78, 85, 97),
    "dark_grip": (27, 29, 33),
    "bakelite_mag": (181, 71, 40),
    "warm_wood": (168, 103, 54),
    "warm_wood_recess": (123, 72, 36),
}

# GLB-space landmarks (x = muzzle, y = up, z = right):
GRIP = (-0.076, -0.024, 0.0)         # right-hand web at upper pistol grip
BUTT = (-0.365, -0.016, 0.0)         # triangle-stock buttplate centre
GUARD = (0.088, -0.002, 0.0)         # front of magazine well / handguard retainer
FORE = (0.195, 0.012, 0.0)           # lower wooden handguard cradle
REAR_SIGHT = (-0.0915, 0.0885, 0.0)  # rear sight U-notch top
FRONT_SIGHT = (0.2745, 0.0890, 0.0)  # front sight post tip
BORE_Y = 0.0440


def _srgb(c):
    c = max(0.0, min(1.0, float(c)))
    return round(255.0 * (12.92 * c if c <= 0.0031308 else 1.055 * c ** (1.0 / 2.4) - 0.055))


def _mat_colour_and_grain(g, mat_idx):
    mats = g.get("materials", ())
    mat = mats[mat_idx] if 0 <= mat_idx < len(mats) else {}
    name = str(mat.get("name") or "")
    factor = mat.get("pbrMetallicRoughness", {}).get("baseColorFactor")
    if isinstance(factor, (list, tuple)) and len(factor) >= 3:
        col = tuple(max(8, min(245, _srgb(c))) for c in factor[:3])
    else:
        col = FALLBACK_COLOURS.get(name, (64, 68, 74))
    if "bore" in name:
        grain = 0.0
    elif "wood" in name:
        grain = 0.11
    elif "bakelite" in name:
        grain = 0.09
    else:
        grain = 0.06
    return col, grain


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cell", type=float, default=0.0012,
                    help="vertex-cluster cell in metres (default 1.2 mm)")
    ap.add_argument("--length", type=float, default=LEN_M,
                    help="overall length in metres (default %.3f)" % LEN_M)
    args = ap.parse_args()

    g, binbuf = K._gltf(SRC)
    verts0, tris0, _focus = K._scan(g, binbuf)
    span_x = max(1e-5, max(v[0] for v in verts0) - min(v[0] for v in verts0))
    s = args.length / span_x

    def to_gun(x, y, z):
        return (z * s, (y - GRIP[1]) * s, (x - GRIP[0]) * s)

    verts = [to_gun(*v) for v in verts0]
    mat_info = [_mat_colour_and_grain(g, i) for i in range(max(1, len(g.get("materials", ()))))]

    tris = []
    for idx, mat, group, uv in tris0:
        col, grain = mat_info[mat] if 0 <= mat < len(mat_info) else ((64, 68, 74), 0.06)
        flipped = (idx[0], idx[2], idx[1])
        if grain > 0.0:
            a, b, c = verts[flipped[0]], verts[flipped[1]], verts[flipped[2]]
            h = (round((a[0] + b[0] + c[0]) * 5000) * 374761393
                 + round((a[1] + b[1] + c[1]) * 5000) * 668265263
                 + round((a[2] + b[2] + c[2]) * 5000) * 2147483647) & 0xFFFFFFFF
            h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
            h ^= h >> 16
            k = 0.95 + 0.10 * ((h & 0xFFFF) / 65535.0)
            k *= 1.0 + grain * ((((h >> 16) & 0xFFFF) / 65535.0) * 2.0 - 1.0)
            col = tuple(min(255, max(0, int(v * k))) for v in col)
        tris.append((flipped, mat, group, uv, col))

    out_v, out_f = K._cluster(verts, tris, args.cell)
    used = sorted({i for f in out_f for i in f[0]})
    remap = {old: new for new, old in enumerate(used)}
    final_v = [[round(out_v[i][0], 5), round(out_v[i][1], 5), round(out_v[i][2], 5)] for i in used]
    faces = [[[remap[i] for i in idx], col] for idx, col, _grp in out_f]
    assert all(math.isfinite(c) for v in final_v for c in v)

    zmax = max(v[2] for v in final_v)
    muzzle = [0.0, round((BORE_Y - GRIP[1]) * s, 4), round(zmax, 4)]

    def pt(p):
        return [round(c, 4) for c in to_gun(*p)]

    data = {
        "schema": "ae.mesh/1",
        "id": "kg74u",
        "verts": final_v,
        "faces": faces,
        "tris": len(faces),
        "source": os.path.basename(SRC),
        "meta": {
            "length_m": round(args.length, 4),
            "cell_m": args.cell,
            "grip": [0.0, 0.0, 0.0],
            "muzzle": muzzle,
            "butt": pt(BUTT),
            "guard": pt(GUARD),
            "fore": pt(FORE),
            "sight": pt(REAR_SIGHT),
            "front_sight": pt(FRONT_SIGHT),
            "raw_tris": len(tris0),
        },
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, separators=(",", ":"))
        fh.write("\n")
    print("AE IMPORT KG74U: %d raw tris -> %d faces / %d verts (cell %.4f)"
          % (len(tris0), len(faces), len(final_v), args.cell))
    print("  muzzle", data["meta"]["muzzle"], " butt", data["meta"]["butt"],
          " guard", data["meta"]["guard"], " fore", data["meta"]["fore"])
    print("  ->", os.path.relpath(OUT, ROOT))


if __name__ == "__main__":
    main()
