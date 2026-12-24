"""cast3d.py - 3D (engine3d.Humanoid) looks derived from the 2D cast sheet.

``figure_kit.SPECS`` is the single source of truth for what a cast member
looks like. This module translates a 2D spec into a ``Humanoid`` spec so the
3D rig (M2 sniper, M8 mansion/sniper finale, cast sheets) always matches the
cutscene drawings: same skin/hair/iris colours, hair style, tailoring (shirt,
lapels, tie, buttons, epaulets, medal), long coats, glasses, head bandana,
armband, satchel, cigarette, scar and relative height.

    from cutscenes.cast3d import spec3d, humanoid3d
    hum = humanoid3d("ucilev", rifle="sniper")
    spec = spec3d("vasile", jacket=(30, 30, 30))   # overrides win

Change a look in ``figure_kit.SPECS`` and both renderers follow.
"""
from .figure_kit import SPECS as SPECS_2D

__all__ = ["spec3d", "humanoid3d", "third_person_rifle", "rifle_asset", "ak74_asset",
           "weapon_asset", "RIFLE_ASSETS", "CAST3D_ALIASES", "GEORGE",
           "put_maru_gunship", "maru_gunship_info"]

_BASE_H = 258.0          # 2D height that maps to Humanoid scale 1.0
_CAP_COL = (19, 29, 46)  # figure_kit draws every peaked cap in this navy
_BUCKLE = (174, 155, 106)
_HAIR = {"curly": "curly", "crop": "crop", "slick": "slick", "swept": "swept",
         "mop": "mop", "messy": "mop", "bald_white": "bald",
         "shag": "shag", "fringe": "fringe", "spiky": "spiky"}
# George, the guard from the Shorts and M1's side door. A finished 3D spec: he has
# no 2D figure_kit entry. tools/shorts_kit/cast.py reads it from here.
_SOOT = (20, 21, 32)
GEORGE = dict(skin=(223, 157, 107), hair=(69, 32, 21), hair_style="crop", iris=(50, 84, 66), ears=True,
              jacket=(53, 92, 136), vest=(28, 48, 80), pants=(28, 48, 80), boots=_SOOT, moustache=(70, 32, 18),
              brow_t=4, detail="hd", collar=True, cap=(28, 48, 80), cap_badge=(255, 189, 42), cap_band=_SOOT,
              belt=_SOOT, buckle=(183, 113, 36), accent=(255, 189, 42), glove=(42, 31, 24))
# story names -> figure_kit keys
CAST3D_ALIASES = {"retardovici": "president"}


def film_failed(cache, exc, scene):
    """A 3D take raised: its film stays 2D for this run, and says why on disk."""
    cache["failed"], cache["err"] = True, exc
    print(f"3D take {scene} failed, using 2D ({exc!r})")
    try:
        from engine.core import write_crash_report
        write_crash_report("crash_reports/film3d", exc, extra={"scene": scene})
    except Exception:
        pass


def _head_w(jaw):
    return 1.0 + max(0.0, jaw - 1.0) * 1.5 + min(0.0, jaw - 1.0) * 0.4


def spec3d(who, **overrides):
    """2D figure_kit spec (or a spec dict) -> Humanoid spec dict."""
    if isinstance(who, dict):
        fk = who
    else:
        fk = SPECS_2D[CAST3D_ALIASES.get(who, who)]
    coat = fk["coat"]
    vest = fk.get("vest")
    out = dict(
        skin=fk["skin"], hair=fk["hair"], jacket=coat, vest=vest,
        pants=fk["trousers"], boots=fk["shoes"], glove=fk.get("glove"),
        accent=fk.get("patch"), iris=fk.get("iris"), ears=True,
        brow_t=fk.get("brow", 2), head_w=_head_w(fk.get("jaw", 1.0)),
        hair_style=_HAIR.get(fk.get("hair_style"), "crop"),
        scale=fk.get("height", _BASE_H) / _BASE_H, bulk=fk.get("bulk", 1.0),
        belt=fk.get("belt"), buckle=_BUCKLE if fk.get("belt") else None,
        stubble_t=.18, pouches=bool(vest), armband=fk.get("armband") or coat, cuff=fk.get("shirt") if vest is None and not fk.get("long_coat") else None,
    )
    neck = fk.get("neck")    # casual wear (hoodie / tee / open shirt): no tailoring decals
    tailoring = () if neck else ("buttons", "epaulets", "medal", "tie", "lapel", "shirt")
    for k in ("stubble", "beard", "moustache", "moustache_h", "cig", "scar",
              "glasses", "bandana", "satchel", "bracelets", "hat") + tailoring:
        if fk.get(k):
            out[k] = fk[k]
    if neck:
        out["cuff"] = None
        if neck == "hood":
            out["hoodie"] = True
        elif neck == "crew":
            out["crew"] = True
        if neck == "open":
            out["inner"] = fk.get("inner", fk["shirt"])
        for k in ("strings", "straps", "sleeves", "print", "plaid", "boots_h", "rips", "sole"):
            if fk.get(k):
                out[k] = fk[k]
        if fk.get("pack"):
            out["backpack"] = fk["pack"]
    elif fk.get("sole"):
        out["sole"] = fk["sole"]
    if fk.get("cap"):
        out["cap"] = _CAP_COL
    if fk.get("long_coat"):
        out["long_coat"] = coat
        out["coat_len"] = 0.56 if fk.get("height", _BASE_H) < 250 else 0.42
    out.update(overrides)
    return out


_RIFLE_CACHE = {}
# Baked ae.mesh/1 weapons a spec may name directly. All share one gun-space
# frame: +z is the muzzle and the origin is the right hand on the pistol grip,
# so they drop into ``Humanoid._rifle`` without a transform.
RIFLE_ASSETS = ("akrifle", "ak74", "sniper_rifle")


def weapon_asset(name):
    """(mesh, muzzle) of a baked ae.mesh/1 weapon in RIFLE_ASSETS, grip at the
    hand joint and +z muzzle; (None, None) if the asset is missing or corrupt.
    Loaded once and shared: the rig only ever reads the mesh."""
    if name not in _RIFLE_CACHE:
        out = (None, None)
        try:
            import json
            import os
            from engine3d.core import Mesh
            from game.render3d_bridge import MESHES_DIR
            with open(os.path.join(MESHES_DIR, "%s.mesh.json" % name), encoding="utf-8") as fh:
                data = json.load(fh)
            if data.get("schema") == "ae.mesh/1":
                m = Mesh()
                m.verts = [tuple(float(c) for c in v) for v in data["verts"]]
                m.faces = [(tuple(f[0]), tuple(f[1]), 2, True, False) for f in data["faces"]]
                out = (m, tuple(float(c) for c in data["meta"]["muzzle"]))
        except Exception:
            pass
        _RIFLE_CACHE[name] = out
    return _RIFLE_CACHE[name]


def rifle_asset():
    """(mesh, muzzle) of the shared Guard rifle (tools/ae_import_akrifle.py)."""
    return weapon_asset("akrifle")


def ak74_asset():
    """(mesh, muzzle) of the code-authored AK-74 (tools/ae_build_ak74.py)."""
    return weapon_asset("ak74")


def _attach(hum, name):
    """Put the baked weapon ``name`` on ``hum`` as its rig rifle."""
    mesh, muzzle = weapon_asset(name)
    if mesh is None:
        return hum          # missing asset -> the procedural rifle stays
    hum._rifle = mesh
    hum._weapon = name
    hum._muzzle_z = muzzle[2]
    # GL caches rig templates by spec repr; each gun needs its own, or it
    # reuses the procedural box-rifle VBO.
    hum._gl_spec_key = repr(sorted((getattr(hum, "spec", None) or {}).items())) + "|" + name
    return hum


def third_person_rifle(hum):
    """Swap a plain ``rifle`` rig's box gun for the shared AK asset and return it.

    A spec may also name a baked weapon directly (``rifle="ak74"``).  Anything
    else is left alone: sniper / os12 / shotgun / k9 (and any rig that already
    carries a custom ``_weapon``) keep their own mesh.  Missing asset -> the
    procedural rifle stays, so every scene still renders.
    """
    spec = getattr(hum, "spec", None) or {}
    want = spec.get("rifle")
    if getattr(hum, "_weapon", None) or want not in ("rifle",) + RIFLE_ASSETS:
        return hum
    return _attach(hum, want if want in RIFLE_ASSETS else "akrifle")


def humanoid3d(who, **overrides):
    """-> engine3d.Humanoid built from the 2D spec (+ overrides, e.g. rifle=)."""
    from engine3d import Humanoid  # lazy: keep cutscenes importable without the 3D stack
    return third_person_rifle(Humanoid(spec3d(who, **overrides)))


_MARU_CACHE = {}


def _resolve_glb(rel_path):
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(os.path.dirname(here))
    for base in (root, os.getcwd()):
        cand = os.path.join(base, rel_path)
        if os.path.isfile(cand):
            return cand
    return None


def _load_maru_glb(path):
    """Self-contained binary glTF 2.0 loader for ``assets/3D/maru_gunship.glb``."""
    import base64
    import io
    import json
    import os
    import struct
    from engine3d.core import Mesh

    with open(path, "rb") as fh:
        raw = fh.read()
    if len(raw) < 20 or raw[:4] != b"glTF":
        raise ValueError(f"{path}: not a binary GLB")
    off, gltf, bin_buf = 12, None, b""
    while off + 8 <= len(raw):
        clen, ctype = struct.unpack_from("<II", raw, off)
        off += 8
        chunk = raw[off:off + clen]
        off += clen
        if ctype == 0x4E4F534A:
            gltf = json.loads(chunk.decode("utf-8").rstrip("\x00 "))
        elif ctype == 0x004E4942:
            bin_buf = chunk
    if gltf is None:
        raise ValueError(f"{path}: missing JSON chunk")

    buffers = []
    for b in gltf.get("buffers", []):
        uri = b.get("uri")
        if not uri:
            buffers.append(bin_buf)
        elif uri.startswith("data:"):
            buffers.append(base64.b64decode(uri.split(",", 1)[1]))
        else:
            with open(os.path.join(os.path.dirname(path), uri), "rb") as bf:
                buffers.append(bf.read())
    if not buffers:
        buffers = [bin_buf]

    comp_info = {
        5120: ("b", 1, 127.0), 5121: ("B", 1, 255.0),
        5122: ("h", 2, 32767.0), 5123: ("H", 2, 65535.0),
        5125: ("I", 4, 4294967295.0), 5126: ("f", 4, 1.0),
    }
    type_n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}

    def read_acc(idx):
        acc = gltf["accessors"][idx]
        count, ncomp = int(acc["count"]), type_n[acc["type"]]
        if "bufferView" not in acc:
            return [(0.0,) * ncomp] * count
        bv = gltf["bufferViews"][acc["bufferView"]]
        buf = buffers[bv.get("buffer", 0)]
        base = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
        fmt, csz, div = comp_info[acc["componentType"]]
        stride = bv.get("byteStride") or (ncomp * csz)
        norm = bool(acc.get("normalized")) and acc["componentType"] != 5126
        pack_fmt = "<" + fmt * ncomp
        out = []
        for i in range(count):
            vals = struct.unpack_from(pack_fmt, buf, base + i * stride)
            if norm:
                vals = tuple(max(-1.0, v / div) for v in vals)
            out.append(vals)
        return out

    def mat_mul(a, b):
        out = [0.0] * 16
        for r in range(4):
            a0, a1, a2, a3 = a[r * 4:r * 4 + 4]
            for c in range(4):
                out[r * 4 + c] = a0 * b[c] + a1 * b[4 + c] + a2 * b[8 + c] + a3 * b[12 + c]
        return out

    def node_mat(node):
        if "matrix" in node:
            cm = node["matrix"]
            return [cm[c * 4 + r] for r in range(4) for c in range(4)]
        tx, ty, tz = node.get("translation", (0.0, 0.0, 0.0))
        qx, qy, qz, qw = node.get("rotation", (0.0, 0.0, 0.0, 1.0))
        sx, sy, sz = node.get("scale", (1.0, 1.0, 1.0))
        xx, yy, zz = qx * qx, qy * qy, qz * qz
        xy, xz, yz = qx * qy, qx * qz, qy * qz
        wx, wy, wz = qw * qx, qw * qy, qw * qz
        return [
            (1.0 - 2.0 * (yy + zz)) * sx, 2.0 * (xy - wz) * sy, 2.0 * (xz + wy) * sz, tx,
            2.0 * (xy + wz) * sx, (1.0 - 2.0 * (xx + zz)) * sy, 2.0 * (yz - wx) * sz, ty,
            2.0 * (xz - wy) * sx, 2.0 * (yz + wx) * sy, (1.0 - 2.0 * (xx + yy)) * sz, tz,
            0.0, 0.0, 0.0, 1.0,
        ]

    tex_cache = {}

    def get_tex(tex_idx):
        if tex_idx in tex_cache:
            return tex_cache[tex_idx]
        surf = None
        try:
            src_idx = gltf["textures"][tex_idx]["source"]
            img = gltf["images"][src_idx]
            ibytes = None
            if "bufferView" in img:
                bv = gltf["bufferViews"][img["bufferView"]]
                buf = buffers[bv.get("buffer", 0)]
                b0 = bv.get("byteOffset", 0)
                ibytes = buf[b0:b0 + bv["byteLength"]]
            elif "uri" in img:
                uri = img["uri"]
                ibytes = (base64.b64decode(uri.split(",", 1)[1]) if uri.startswith("data:")
                          else open(os.path.join(os.path.dirname(path), uri), "rb").read())
            if ibytes:
                from engine.assets import load_image as _load_image
                surf = _load_image(io.BytesIO(ibytes))
        except Exception:
            surf = None
        tex_cache[tex_idx] = surf
        return surf

    mesh, face_paths = Mesh(), []
    mats = gltf.get("materials", [])

    def emit_node(node_idx, parent_m, path_prefix=""):
        node = gltf["nodes"][node_idx]
        cur_m = mat_mul(parent_m, node_mat(node))
        raw_name = (node.get("name") or "").strip()
        cur_path = (f"{path_prefix}/{raw_name}" if (path_prefix and raw_name)
                    else (raw_name or path_prefix)).lower()
        if "mesh" in node:
            gmesh = gltf["meshes"][node["mesh"]]
            for prim in gmesh.get("primitives", []):
                mode = prim.get("mode", 4)
                attrs = prim.get("attributes", {})
                if mode not in (4, 5) or "POSITION" not in attrs:
                    continue
                pos = read_acc(attrs["POSITION"])
                uvs = read_acc(attrs["TEXCOORD_0"]) if "TEXCOORD_0" in attrs else None
                cols = read_acc(attrs["COLOR_0"]) if "COLOR_0" in attrs else None
                idx = ([x[0] for x in read_acc(prim["indices"])] if "indices" in prim
                       else list(range(len(pos))))
                tris = ([(idx[k], idx[k + 1], idx[k + 2]) for k in range(0, len(idx) - 2, 3)]
                        if mode == 4 else
                        [((idx[k], idx[k + 2], idx[k + 1]) if k % 2 else (idx[k], idx[k + 1], idx[k + 2]))
                         for k in range(len(idx) - 2)])
                mat = mats[prim["material"]] if "material" in prim and prim["material"] < len(mats) else {}
                pbr = mat.get("pbrMetallicRoughness", {})
                bcf = pbr.get("baseColorFactor", (1.0, 1.0, 1.0, 1.0))
                em = mat.get("emissiveFactor", (0.0, 0.0, 0.0))
                tex_s = get_tex(pbr["baseColorTexture"]["index"]) if "baseColorTexture" in pbr else None
                tw, th = tex_s.get_size() if tex_s is not None else (0, 0)
                base_v = len(mesh.verts)
                for x, y, z in pos:
                    mesh.verts.append((
                        cur_m[0] * x + cur_m[1] * y + cur_m[2] * z + cur_m[3],
                        cur_m[4] * x + cur_m[5] * y + cur_m[6] * z + cur_m[7],
                        cur_m[8] * x + cur_m[9] * y + cur_m[10] * z + cur_m[11],
                    ))
                srgb_bcf = tuple(max(0.0, min(1.0, c)) ** (1.0 / 2.2) for c in bcf[:3])
                is_em = max(em) > 0.25
                for a, b, c in tris:
                    rgb = [255.0, 255.0, 255.0]
                    if tex_s is not None and uvs is not None:
                        u = (uvs[a][0] + uvs[b][0] + uvs[c][0]) / 3.0
                        v = (uvs[a][1] + uvs[b][1] + uvs[c][1]) / 3.0
                        px = min(tw - 1, max(0, int((u if 0.0 <= u <= 1.0 else (u % 1.0)) * (tw - 1))))
                        py = min(th - 1, max(0, int((v if 0.0 <= v <= 1.0 else (v % 1.0)) * (th - 1))))
                        tc = tex_s.get_at((px, py))
                        rgb = [tc[0], tc[1], tc[2]]
                    if cols is not None:
                        for ch in range(3):
                            vc = max(0.0, (cols[a][ch] + cols[b][ch] + cols[c][ch]) / 3.0)
                            rgb[ch] *= vc ** (1.0 / 2.2)
                    col = tuple(max(0, min(255, int(rgb[ch] * srgb_bcf[ch]))) for ch in range(3))
                    mesh.faces.append(((base_v + a, base_v + b, base_v + c), col, 2, True, is_em))
                    face_paths.append(cur_path)
        for ch in node.get("children", []):
            emit_node(ch, cur_m, cur_path)

    ident = [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0,
             0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]
    scene_idx = gltf.get("scene", 0)
    roots = gltf.get("scenes", [{"nodes": list(range(len(gltf.get("nodes", []))))}])[scene_idx].get("nodes", [])
    for rn in roots:
        emit_node(rn, ident)
    return mesh, face_paths


def _submesh(src, face_indices, origin=(0.0, 0.0, 0.0)):
    from engine3d.core import Mesh
    out, remap = Mesh(), {}
    for k in face_indices:
        f = src.faces[k]
        idx = []
        for i in f[0]:
            if i not in remap:
                remap[i] = len(out.verts)
                v = src.verts[i]
                out.verts.append((v[0] - origin[0], v[1] - origin[1], v[2] - origin[2]))
            idx.append(remap[i])
        out.faces.append((tuple(idx),) + tuple(f[1:]))
    return out


def _maru_parts():
    got = _MARU_CACHE.get("parts")
    if got is not None:
        return got
    import os
    from engine3d.core import Mesh, box
    glb = _resolve_glb(os.path.join("assets", "3D", "maru_gunship.glb"))
    if glb is None:
        fuse = Mesh()
        fuse.add(box(2.2, 2.0, 6.4, (44, 50, 44), center=(0.0, 1.5, 0.4)))
        boom = box(0.45, 0.55, 5.2, (40, 46, 40), center=(0.0, 1.7, -4.8))
        main_r = box(9.6, 0.08, 0.34, (24, 26, 28), center=(0.0, 0.0, 0.0))
        tail_r = box(0.08, 1.6, 0.22, (24, 26, 28), center=(0.0, 0.0, 0.0))
        info = {"main_hub": (0.0, 2.95, 0.25), "tail_hub": (-0.22, 2.60, -6.05),
                "pilot_seat": (-0.42, 0.62, 1.92), "floor_y": 0.574,
                "pintle_top": (0.94, 1.22, 0.30), "roof_beacon": (0.0, 3.09, -6.18)}
        got = _MARU_CACHE["parts"] = (fuse, boom, main_r, tail_r, info)
        return got
    raw, face_paths = _load_maru_glb(glb)
    fuse_idx, boom_idx, main_idx, tail_idx = [], [], [], []
    for k, fp in enumerate(face_paths):
        root = fp.split("/", 1)[0]
        if root == "heli_tail_boom":
            boom_idx.append(k)
        elif root == "main_rotor":
            main_idx.append(k)
        elif root == "tail_rotor":
            tail_idx.append(k)
        else:
            fuse_idx.append(k)

    def _hub(f_idx, fallback):
        vs = [raw.verts[i] for k in f_idx for i in raw.faces[k][0]]
        if not vs:
            return fallback
        return tuple(0.5 * (min(v[a] for v in vs) + max(v[a] for v in vs)) for a in range(3))

    main_hub = _hub(main_idx, (0.0, 3.03, 0.25))
    tail_hub = _hub(tail_idx, (-0.22, 2.68, -6.05))
    info = {
        "main_hub": main_hub, "tail_hub": tail_hub,
        "pilot_seat": (-0.42, 0.62, 1.92), "floor_y": 0.574,
        "pintle_top": (0.94, 1.22, 0.30), "roof_beacon": (0.0, 3.09, -6.18),
    }
    got = _MARU_CACHE["parts"] = (
        _submesh(raw, fuse_idx), _submesh(raw, boom_idx),
        _submesh(raw, main_idx, main_hub), _submesh(raw, tail_idx, tail_hub), info,
    )
    return got


def maru_gunship_info():
    """Anchor/metrics dict of Maru's gunship GLB (``assets/3D/maru_gunship.glb``)."""
    return dict(_maru_parts()[4])


def _put_mesh_xf(r, key, mesh, m3, pos):
    """Submit a cached GLB submesh with 3x3 rotation ``m3`` and translation ``pos``."""
    from engine3d.core import m_apply
    if hasattr(r, "add_packed"):
        import numpy as np
        rows = _MARU_CACHE.get(("rows", key))
        if rows is None:
            faces = [(f[0], f[1], f[2], f[3], None, f[4]) for f in mesh.faces]
            rows = _MARU_CACHE[("rows", key)] = r.pack(mesh.verts, faces)
        if rows is None:
            return
        mt = np.array(((m3[0], m3[3], m3[6]),
                       (m3[1], m3[4], m3[7]),
                       (m3[2], m3[5], m3[8])), dtype=np.float32)
        out = rows.copy()
        out[:, 0:3] = rows[:, 0:3] @ mt + np.array(pos, dtype=np.float32)
        out[:, 6:9] = rows[:, 6:9] @ mt
        r.add_packed(out)
        return
    wverts = [tuple(a + b for a, b in zip(m_apply(m3, v), pos)) for v in mesh.verts]
    faces = [(f[0], f[1], f[2], f[3], None, f[4]) for f in mesh.faces]
    r.add_dynamic(wverts, faces)


def put_maru_gunship(r, pos, yaw, pitch=0.0, roll=0.0, main_spin=0.0, tail_spin=0.0, *,
                     tail_on=True, main_on=True, burned=False, fpv=False):
    """Submit Maru's open-bay gunship (``assets/3D/maru_gunship.glb``) to ``r``.

    Pure shared helper (zero mission imports); uses ``rot_y(yaw) * rot_x(pitch) * rot_z(roll)``
    matching ``chase_set.put_maru_gunship`` roll polarity.
    """
    from engine3d.core import m_apply, m_mul, rot_x, rot_y, rot_z
    fuse, boom, main_r, tail_r, info = _maru_parts()
    m_air = m_mul(rot_y(yaw), m_mul(rot_x(pitch), rot_z(roll)))
    if fuse.faces:
        _put_mesh_xf(r, "fuse", fuse, m_air, pos)
    if tail_on and boom.faces:
        _put_mesh_xf(r, "boom", boom, m_air, pos)
    if main_on and not fpv and main_r.faces:
        mh = tuple(a + b for a, b in zip(m_apply(m_air, info["main_hub"]), pos))
        _put_mesh_xf(r, "main", main_r, m_mul(m_air, rot_y(main_spin)), mh)
    if tail_on and tail_r.faces:
        th = tuple(a + b for a, b in zip(m_apply(m_air, info["tail_hub"]), pos))
        _put_mesh_xf(r, "tail", tail_r, m_mul(m_air, rot_x(tail_spin)), th)
    return True
