"""Import assets/3D/sz84_case_bomb.glb -> src/game/content/meshes/sz84_bomb.mesh.json.

Preserves the articulated node hierarchy of ``sz84_case_bomb.glb`` so runtime
code can hinge the lid from closed (-102 deg) to open (0 deg), flip the red
toggle safety guard, throw the arming switch, spin the brass rotary dial, sever
the red copper detonator lead, light the amber/red/green display & beacon, and
drive finger/IK targets onto the exact 3D coordinates of ``key_1``..``key_ENT``.

Remains 100% ``ae.mesh/1`` compatible (top-level ``verts``/``faces`` form the
complete open case; ``meta.part_faces``/``meta.pivots``/``meta.keys`` provide
the articulation metadata, mirroring ``k93d.mesh.json``).
"""
import argparse
import json
import math
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
TOOLS_DIR = os.path.join(ROOT, "tools")
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

import ae_import_k93d as imp  # noqa: E402

SRC_GLB = os.path.join(ROOT, "assets", "3D", "sz84_case_bomb.glb")
DST_JSON = os.path.join(ROOT, "src", "game", "content", "meshes", "sz84_bomb.mesh.json")

_COMP_FMT = {
    5120: ("b", 1),
    5121: ("B", 1),
    5122: ("h", 2),
    5123: ("H", 2),
    5125: ("I", 4),
    5126: ("f", 4),
}
_TYPE_COUNT = {
    "SCALAR": 1,
    "VEC2": 2,
    "VEC3": 3,
    "VEC4": 4,
    "MAT4": 16,
}
_KEY_NAMES = {
    "key_1": "1", "key_2": "2", "key_3": "3",
    "key_4": "4", "key_5": "5", "key_6": "6",
    "key_7": "7", "key_8": "8", "key_9": "9",
    "key_CLR": "CLR", "key_0": "0", "key_ENT": "ENT",
}
_PART_ORDER = ("base", "lid", "guard", "lever", "dial", "wire_red", "display", "beacon")


def _m4_ident():
    return (
        1.0, 0.0, 0.0, 0.0,
        0.0, 1.0, 0.0, 0.0,
        0.0, 0.0, 1.0, 0.0,
        0.0, 0.0, 0.0, 1.0,
    )


def _m4_mul(a, b):
    out = [0.0] * 16
    for r in range(4):
        r4 = r * 4
        for c in range(4):
            out[r4 + c] = (
                a[r4 + 0] * b[0 + c]
                + a[r4 + 1] * b[4 + c]
                + a[r4 + 2] * b[8 + c]
                + a[r4 + 3] * b[12 + c]
            )
    return tuple(out)


def _m4_apply(m, v):
    x, y, z = v
    return (
        m[0] * x + m[1] * y + m[2] * z + m[3],
        m[4] * x + m[5] * y + m[6] * z + m[7],
        m[8] * x + m[9] * y + m[10] * z + m[11],
    )


def _node_matrix(node):
    if "matrix" in node:
        # glTF matrices are column-major; transpose to row-major.
        cm = [float(x) for x in node["matrix"]]
        return (
            cm[0], cm[4], cm[8], cm[12],
            cm[1], cm[5], cm[9], cm[13],
            cm[2], cm[6], cm[10], cm[14],
            cm[3], cm[7], cm[11], cm[15],
        )
    tx, ty, tz = [float(v) for v in node.get("translation", (0.0, 0.0, 0.0))]
    qx, qy, qz, qw = [float(v) for v in node.get("rotation", (0.0, 0.0, 0.0, 1.0))]
    sx, sy, sz = [float(v) for v in node.get("scale", (1.0, 1.0, 1.0))]
    xx, yy, zz = qx * qx, qy * qy, qz * qz
    xy, xz, yz = qx * qy, qx * qz, qy * qz
    wx, wy, wz = qw * qx, qw * qy, qw * qz
    return (
        (1.0 - 2.0 * (yy + zz)) * sx, 2.0 * (xy - wz) * sy, 2.0 * (xz + wy) * sz, tx,
        2.0 * (xy + wz) * sx, (1.0 - 2.0 * (xx + zz)) * sy, 2.0 * (yz - wx) * sz, ty,
        2.0 * (xz - wy) * sx, 2.0 * (yz + wx) * sy, (1.0 - 2.0 * (xx + yy)) * sz, tz,
        0.0, 0.0, 0.0, 1.0,
    )


def _read_accessor(g, binbuf, acc_idx):
    acc = g["accessors"][acc_idx]
    bv = g["bufferViews"][acc["bufferView"]]
    fmt_c, csize = _COMP_FMT[acc["componentType"]]
    ncomp = _TYPE_COUNT[acc["type"]]
    count = int(acc["count"])
    stride = int(bv.get("byteStride") or (csize * ncomp))
    base_off = int(bv.get("byteOffset", 0)) + int(acc.get("byteOffset", 0))
    st = struct.Struct("<" + fmt_c * ncomp)
    out = []
    if ncomp == 1:
        for i in range(count):
            out.append(st.unpack_from(binbuf, base_off + i * stride)[0])
    else:
        for i in range(count):
            out.append(st.unpack_from(binbuf, base_off + i * stride))
    return out


def _lin_to_srgb(c):
    c = max(0.0, min(1.0, float(c)))
    if c <= 0.0031308:
        v = 12.92 * c
    else:
        v = 1.055 * (c ** (1.0 / 2.4)) - 0.055
    return max(0, min(255, int(round(v * 255.0))))


def _material_rgb(g, mat_idx):
    mats = g.get("materials") or ()
    if mat_idx is None or mat_idx < 0 or mat_idx >= len(mats):
        return (128, 128, 128)
    pbr = mats[mat_idx].get("pbrMetallicRoughness") or {}
    fac = pbr.get("baseColorFactor") or (0.5, 0.5, 0.5, 1.0)
    return (_lin_to_srgb(fac[0]), _lin_to_srgb(fac[1]), _lin_to_srgb(fac[2]))


def _classify_part(path_names):
    for nm in reversed(path_names):
        if nm == "case_lid":
            return "lid"
        if nm == "toggle_safety_guard":
            return "guard"
        if nm == "toggle_lever":
            return "lever"
        if nm in ("dial_brass_knob", "dial_pointer"):
            return "dial"
        if nm == "copper_lead_red":
            return "wire_red"
        if nm == "display_emissive":
            return "display"
        if nm == "beacon_emissive":
            return "beacon"
    return "base"


def _cluster_part(verts, tris, cell):
    """Vertex-cluster one articulated group so moving parts never weld to base."""
    vmap = {}
    out_verts = []
    out_faces = []
    inv = 1.0 / max(1e-5, float(cell))
    for pts, rgb, em in tris:
        ids = []
        for vx, vy, vz in pts:
            key = (int(round(vx * inv)), int(round(vy * inv)), int(round(vz * inv)))
            vi = vmap.get(key)
            if vi is None:
                vi = len(out_verts)
                vmap[key] = vi
                out_verts.append((vx, vy, vz))
            ids.append(vi)
        if len(set(ids)) < 3:
            continue
        out_faces.append((ids, rgb, 1 if em else 0))
    return out_verts, out_faces


def build_bomb(src=SRC_GLB, dst=DST_JSON, target_span=0.38, cell=0.0018):
    g, binbuf = imp._gltf(src)
    nodes = g.get("nodes") or []
    meshes = g.get("meshes") or []
    scenes = g.get("scenes") or []
    root_nodes = scenes[g.get("scene", 0)].get("nodes", []) if scenes else list(range(len(nodes)))

    # Collect world-space triangles per articulated part and per named node.
    part_tris_raw = {k: [] for k in _PART_ORDER}
    node_pts = {}

    def _walk(ni, parent_m, path_names):
        node = nodes[ni]
        name = node.get("name") or ("node_%d" % ni)
        cur_m = _m4_mul(parent_m, _node_matrix(node))
        cur_path = path_names + (name,)
        mi = node.get("mesh")
        if mi is not None and 0 <= mi < len(meshes):
            part = _classify_part(cur_path)
            em = part in ("display", "beacon")
            for prim in meshes[mi].get("primitives", ()):
                attrs = prim.get("attributes") or {}
                if "POSITION" not in attrs:
                    continue
                pos_raw = _read_accessor(g, binbuf, attrs["POSITION"])
                wpos = [_m4_apply(cur_m, p) for p in pos_raw]
                if "indices" in prim:
                    idxs = _read_accessor(g, binbuf, prim["indices"])
                else:
                    idxs = list(range(len(wpos)))
                rgb = _material_rgb(g, prim.get("material"))
                pts_acc = node_pts.setdefault(name, [])
                pts_acc.extend(wpos)
                for i in range(0, len(idxs) - 2, 3):
                    p0, p1, p2 = wpos[idxs[i]], wpos[idxs[i + 1]], wpos[idxs[i + 2]]
                    part_tris_raw[part].append(((p0, p1, p2), rgb, em))
        for ch in node.get("children", ()):
            _walk(ch, cur_m, cur_path)

    for rn in root_nodes:
        _walk(rn, _m4_ident(), ())

    # Compute grounding & centering from case_base so the open lid overhang
    # never shifts the case body off-center.
    base_pts = []
    for nm, pts in node_pts.items():
        if nm.startswith(("base_", "bumper_", "side_", "hinge_")):
            base_pts.extend(pts)
    if not base_pts:
        for pts in node_pts.values():
            base_pts.extend(pts)
    if not base_pts:
        raise RuntimeError("No geometry found in %s" % src)

    bx0, bx1 = min(p[0] for p in base_pts), max(p[0] for p in base_pts)
    by0 = min(p[1] for p in base_pts)
    bz0, bz1 = min(p[2] for p in base_pts), max(p[2] for p in base_pts)
    cx = 0.5 * (bx0 + bx1)
    cz = 0.5 * (bz0 + bz1)
    base_w = max(1e-4, bx1 - bx0)
    scale = float(target_span) / base_w

    def _to_engine(p):
        # Right-handed glTF (+Z toward viewer) -> left-handed engine3d (+Z away).
        # Handle/latches land at -Z (near viewer), hinges/lid at +Z (back),
        # batteries on -X (left), keypad/switches on +X (right).
        return ((p[0] - cx) * scale, (p[1] - by0) * scale, -(p[2] - cz) * scale)

    def _node_box(names):
        pts = []
        for nm in names:
            for p in node_pts.get(nm, ()):
                pts.append(_to_engine(p))
        if not pts:
            return None
        return (
            min(p[0] for p in pts), max(p[0] for p in pts),
            min(p[1] for p in pts), max(p[1] for p in pts),
            min(p[2] for p in pts), max(p[2] for p in pts),
        )

    # Convert & cluster each articulated group independently (flipping winding
    # to preserve outward normals across the Z mirror).
    all_verts = []
    all_faces = []
    part_faces = {}
    for pname in _PART_ORDER:
        converted = []
        for (p0, p1, p2), rgb, em in part_tris_raw[pname]:
            converted.append(((_to_engine(p0), _to_engine(p2), _to_engine(p1)), rgb, em))
        pverts, pfaces = _cluster_part([], converted, cell)
        v_off = len(all_verts)
        all_verts.extend(pverts)
        f_ids = []
        for idx, rgb, em in pfaces:
            f_ids.append(len(all_faces))
            all_faces.append([[i + v_off for i in idx], [int(rgb[0]), int(rgb[1]), int(rgb[2])], em])
        part_faces[pname] = f_ids

    # Exact articulation pivots in engine3d space
    hb = _node_box(("hinge_left", "hinge_right"))
    hinge_piv = (
        [0.0, round(0.5 * (hb[2] + hb[3]), 4), round(0.5 * (hb[4] + hb[5]), 4)]
        if hb else [0.0, round(0.105 * scale, 4), round(0.138 * scale, 4)]
    )

    # Exact closed-lid angle: rotate lid front catches down onto base front rim.
    lb = _node_box(("lid_catch_left", "lid_catch_right"))
    if lb:
        dy_l = 0.5 * (lb[2] + lb[3]) - hinge_piv[1]
        dz_l = 0.5 * (lb[4] + lb[5]) - hinge_piv[2]
        lid_closed_deg = round(-90.0 - math.degrees(math.atan2(dz_l, dy_l)), 2)
    else:
        lid_closed_deg = -102.2

    gb = _node_box(("guard_hood_top", "guard_cheek_left", "guard_cheek_right"))
    guard_piv = (
        [round(0.5 * (gb[0] + gb[1]), 4), round(gb[2] + 0.001, 4), round(gb[5] - 0.003, 4)]
        if gb else [round(0.140 * scale, 4), round(0.088 * scale, 4), round(0.008 * scale, 4)]
    )

    nb = _node_box(("toggle_hex_nut",))
    lever_piv = (
        [round(0.5 * (nb[0] + nb[1]), 4), round(nb[2] + 0.001, 4), round(0.5 * (nb[4] + nb[5]), 4)]
        if nb else [round(0.140 * scale, 4), round(0.086 * scale, 4), round(-0.019 * scale, 4)]
    )

    db = _node_box(("dial_brass_knob",))
    dial_piv = (
        [round(0.5 * (db[0] + db[1]), 4), round(db[2], 4), round(0.5 * (db[4] + db[5]), 4)]
        if db else [round(0.140 * scale, 4), round(0.085 * scale, 4), round(-0.078 * scale, 4)]
    )

    wb = _node_box(("copper_lead_red",))
    wire_piv = (
        [round(0.5 * (wb[0] + wb[1]), 4), round(0.5 * (wb[2] + wb[3]), 4), round(0.5 * (wb[4] + wb[5]), 4)]
        if wb else [round(-0.016 * scale, 4), round(0.106 * scale, 4), round(0.050 * scale, 4)]
    )

    bb = _node_box(("beacon_emissive",))
    led_pos = (
        [round(0.5 * (bb[0] + bb[1]), 4), round(bb[3] + 0.002, 4), round(0.5 * (bb[4] + bb[5]), 4)]
        if bb else [round(0.144 * scale, 4), round(0.104 * scale, 4), round(0.072 * scale, 4)]
    )

    keys_meta = {}
    for kn, label in _KEY_NAMES.items():
        kb = _node_box((kn,))
        if kb:
            keys_meta[label] = [
                round(0.5 * (kb[0] + kb[1]), 4),
                round(kb[3], 4),
                round(0.5 * (kb[4] + kb[5]), 4),
            ]

    xs_out = [v[0] for v in all_verts]
    ys_out = [v[1] for v in all_verts]
    zs_out = [v[2] for v in all_verts]
    base_b = _node_box(("base_floor", "base_wall_front", "base_wall_back", "base_wall_left", "base_wall_right"))

    payload = {
        "schema": "ae.mesh/1",
        "source": os.path.basename(src),
        "verts": [[round(v[0], 4), round(v[1], 4), round(v[2], 4)] for v in all_verts],
        "faces": all_faces,
        "meta": {
            "size": [
                round(max(xs_out) - min(xs_out), 4),
                round(max(ys_out) - min(ys_out), 4),
                round(max(zs_out) - min(zs_out), 4),
            ],
            "base_bounds": [round(x, 4) for x in base_b] if base_b else [-0.19, 0.19, 0.0, 0.105, -0.14, 0.14],
            "led": led_pos,
            "lid_closed_deg": lid_closed_deg,
            "pivots": {
                "hinge": hinge_piv,
                "guard": guard_piv,
                "lever": lever_piv,
                "dial": dial_piv,
                "wire_red": wire_piv,
            },
            "keys": keys_meta,
            "part_faces": part_faces,
        },
    }
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, separators=(",", ":"))
        fh.write("\n")
    counts = ", ".join("%s=%d" % (k, len(part_faces[k])) for k in _PART_ORDER)
    print("OK %s -> %s (%d verts, %d faces, lid_closed=%.1f deg; %s)" % (
        os.path.basename(src), os.path.relpath(dst, ROOT),
        len(all_verts), len(all_faces), lid_closed_deg, counts))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=SRC_GLB)
    ap.add_argument("--dst", default=DST_JSON)
    ap.add_argument("--span", type=float, default=0.38)
    ap.add_argument("--cell", type=float, default=0.0018)
    args = ap.parse_args()
    build_bomb(args.src, args.dst, target_span=args.span, cell=args.cell)


if __name__ == "__main__":
    main()
