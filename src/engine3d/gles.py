"""OpenGL ES 3.0 (#version 300 es) shader compatibility layer for engine3d.

Desktop PC runs OpenGL 3.3 Core (``#version 330``) untouched. On Android (or
when ``ACA_GLES=1`` is set), ``compile_program()`` translates ``#version 330``
shaders to ``#version 300 es`` with explicit precision qualifiers required by
OpenGL ES 3.0.
"""
from __future__ import annotations

import os
import re

_VERSION_RE = re.compile(r"^\s*#version\s+330(?:\s+core)?\b.*$", re.MULTILINE)
_CAPS_CACHE: dict[int, dict] = {}
_LAST_CAPS: dict | None = None
_ACTIVE_GLES_CTX = None
_CTX_ACQUIRED = False

# Known-bad mobile GLES driver quirks keyed by case-insensitive GL_RENDERER substring.
# Each entry disables only the broken feature while keeping the rest of GLES3 fast.
_DRIVER_QUIRKS: tuple[tuple[str, dict], ...] = (
    ("powervr", {"disable_pbo": True, "disable_r16f_mrt": True}),
    ("rogue ge8", {"disable_pbo": True, "disable_r16f_mrt": True}),
    ("mali-400", {"disable_pbo": True, "disable_mediump": True, "disable_r16f_mrt": True}),
    ("mali-450", {"disable_pbo": True, "disable_mediump": True, "disable_r16f_mrt": True}),
    ("mali-t7", {"disable_pbo": True, "disable_mediump": True}),
    ("mali-t8", {"disable_pbo": True, "disable_mediump": True}),
    ("adreno (tm) 505", {"disable_pbo": True}),
    ("adreno (tm) 506", {"disable_pbo": True}),
    ("swiftshader", {"disable_pbo": True}),
    ("llvmpipe", {"disable_pbo": True}),
)


def _env_toggle(name: str) -> str:
    """Return 'off', 'force', or 'auto' for an independent GLES feature switch."""
    raw = os.environ.get(name, "").strip().lower()
    if raw in ("0", "false", "off"):
        return "off"
    if raw in ("force", "always"):
        return "force"
    return "auto"


def driver_quirks(renderer: str | None) -> dict:
    """Return matched driver quirk flags for *renderer* (GL_RENDERER string)."""
    out = {
        "matched": [],
        "disable_pbo": False,
        "disable_mediump": False,
        "disable_r16f_mrt": False,
    }
    if not renderer:
        return out
    low = str(renderer).strip().lower()
    if not low:
        return out
    for key, flags in _DRIVER_QUIRKS:
        if key in low:
            out["matched"].append(key)
            for fk, fv in flags.items():
                if fv:
                    out[fk] = True
    return out


def clear_caps_cache() -> None:
    """Clear cached GLES capability probes (used by unit tests)."""
    global _LAST_CAPS
    _CAPS_CACHE.clear()
    _LAST_CAPS = None


def last_gles_caps() -> dict | None:
    """Return the most recently probed caps dict (for diagnostics)."""
    return dict(_LAST_CAPS) if _LAST_CAPS is not None else None


def is_gles_context(ctx) -> bool:
    """True when *ctx* is an OpenGL ES context (Android/EGL) or ``ACA_GLES=1``."""
    if os.environ.get("ACA_GLES", "").strip() == "1":
        return True
    if ctx is None:
        return False
    try:
        ver = str(ctx.info.get("GL_VERSION", "") or "")
        return "OpenGL ES" in ver or "ES " in ver
    except Exception:
        return False


def to_gles300(source: str, *, mobile_mediump: bool = False) -> str:
    """Translate a GLSL 330 Core shader string to GLSL ES 3.00.

    When ``mobile_mediump=True`` (used for lean mobile fragment shaders),
    default float precision is set to ``mediump`` so Mali/Adreno GPUs execute
    color/lighting math at 2x FP16 throughput while explicitly marked ``highp``
    variables (world positions, depth, UVs) keep full precision.
    """
    if "#version 300 es" in source:
        return source
    preamble = [
        "#version 300 es",
        "precision mediump float;" if mobile_mediump else "precision highp float;",
        "precision highp int;",
    ]
    if "sampler2DArray" in source:
        preamble.append("precision highp sampler2DArray;")
    if "sampler2DShadow" in source:
        preamble.append("precision highp sampler2DShadow;")
    if "sampler3D" in source:
        preamble.append("precision highp sampler3D;")
    if "sampler2D" in source:
        preamble.append("precision highp sampler2D;")
    header = "\n".join(preamble)
    if _VERSION_RE.search(source):
        return _VERSION_RE.sub(header, source, count=1)
    return header + "\n" + source


def compile_program(ctx, *, vertex_shader: str, fragment_shader: str,
                    mobile_mediump: bool = False):
    """Compile a ModernGL program, translating to GLSL ES 3.00 on GLES contexts."""
    if is_gles_context(ctx):
        caps = gles_caps(ctx)
        use_mp = bool(mobile_mediump and caps.get("mobile_mediump", True))
        vs = to_gles300(vertex_shader, mobile_mediump=False)
        fs = to_gles300(fragment_shader, mobile_mediump=use_mp)
        try:
            return ctx.program(vertex_shader=vs, fragment_shader=fs)
        except Exception:
            if not use_mp:
                raise
            # Driver rejected mediump fragment shader: fall back to highp permanently.
            caps["mobile_mediump"] = False
            fs_hi = to_gles300(fragment_shader, mobile_mediump=False)
            return ctx.program(vertex_shader=vs, fragment_shader=fs_hi)
    return ctx.program(vertex_shader=vertex_shader, fragment_shader=fragment_shader)


def _probe_fbo_format(ctx, attachments_spec) -> bool:
    """Test whether a tiny 4x4 FBO with ``attachments_spec`` is complete."""
    texs = []
    depth = None
    fbo = None
    try:
        for comps, dtype in attachments_spec:
            t = ctx.texture((4, 4), comps, dtype=dtype)
            texs.append(t)
        depth = ctx.depth_texture((4, 4))
        fbo = ctx.framebuffer(color_attachments=texs, depth_attachment=depth)
        fbo.use()
        fbo.clear(0.0, 0.0, 0.0, 1.0, depth=1.0)
        return True
    except Exception:
        return False
    finally:
        for obj in (fbo, depth, *texs):
            if obj is not None:
                try:
                    obj.release()
                except Exception:
                    pass


def _probe_mediump_shader(ctx) -> bool:
    """Verify the GLES driver compiles a minimal ``precision mediump float`` shader."""
    prog = None
    try:
        vs = "#version 300 es\nin vec2 p;\nvoid main(){gl_Position=vec4(p,0.0,1.0);}\n"
        fs = "#version 300 es\nprecision mediump float;\nout vec4 o;\nvoid main(){o=vec4(1.0);}\n"
        prog = ctx.program(vertex_shader=vs, fragment_shader=fs)
        return True
    except Exception:
        return False
    finally:
        if prog is not None:
            try:
                prog.release()
            except Exception:
                pass


def _probe_pbo_readback(ctx) -> bool:
    """Verify tiny 4x4 FBO -> PBO -> CPU readback works cleanly on this driver."""
    tex = None
    fbo = None
    buf = None
    try:
        tex = ctx.texture((4, 4), 4, dtype="f1")
        fbo = ctx.framebuffer(color_attachments=[tex])
        fbo.use()
        fbo.clear(0.0, 0.0, 0.0, 1.0)
        buf = ctx.buffer(reserve=4 * 4 * 4)
        fbo.read_into(buf, components=4, alignment=1)
        sink = bytearray(4 * 4 * 4)
        buf.read_into(sink)
        return True
    except Exception:
        return False
    finally:
        for obj in (buf, fbo, tex):
            if obj is not None:
                try:
                    obj.release()
                except Exception:
                    pass


def gles_caps(ctx) -> dict:
    """Probe and cache GLES 3.0 FBO, shader precision, and PBO capabilities for *ctx*.

    Desktop OpenGL 3.3 always returns full half-float MRT support without
    running any probe. Mobile GLES probes R16F MRT, ``mediump`` fragment
    shaders, and PBO readback independently, each with its own env off-switch
    (``ACA_GLES_R16F_MRT``, ``ACA_GLES_MEDIUMP``, ``ACA_MOBILE_PBO``) and
    known-bad-driver quirks table keyed on ``GL_RENDERER``.
    """
    global _LAST_CAPS
    cid = id(ctx)
    cached = _CAPS_CACHE.get(cid)
    if cached is not None:
        return cached
    renderer = ""
    try:
        renderer = str(ctx.info.get("GL_RENDERER", "") or "")
    except Exception:
        renderer = ""
    if not is_gles_context(ctx):
        caps = {
            "gles": False,
            "renderer": renderer,
            "color_dtype": "f2",
            "pdepth_spec": (1, "f2"),
            "mobile_color_dtype": "f1",
            "mobile_pdepth_spec": (1, "f2"),
            "mobile_mediump": _env_toggle("ACA_GLES_MEDIUMP") != "off",
            "pbo_ok": _env_toggle("ACA_MOBILE_PBO") != "off",
            "f16_mipmap": True,
            "quirks": [],
        }
        _CAPS_CACHE[cid] = caps
        _LAST_CAPS = caps
        return caps

    quirks = driver_quirks(renderer)

    # 1. Independent R16F MRT probe (off-switch: ACA_GLES_R16F_MRT=0)
    mrt_sw = _env_toggle("ACA_GLES_R16F_MRT")
    if mrt_sw == "off" or (mrt_sw != "force" and quirks["disable_r16f_mrt"]):
        mob_pd = None
    elif _probe_fbo_format(ctx, ((4, "f1"), (1, "f2"))):
        mob_pd = (1, "f2")
    elif _probe_fbo_format(ctx, ((4, "f1"), (4, "f2"))):
        mob_pd = (4, "f2")
    else:
        mob_pd = None

    # 2. Independent mediump fragment shader probe (off-switch: ACA_GLES_MEDIUMP=0)
    mp_sw = _env_toggle("ACA_GLES_MEDIUMP")
    if mp_sw == "off" or (mp_sw != "force" and quirks["disable_mediump"]):
        mob_mp = False
    else:
        mob_mp = _probe_mediump_shader(ctx)

    # 3. Independent PBO readback probe (off-switch: ACA_MOBILE_PBO=0)
    pbo_sw = _env_toggle("ACA_MOBILE_PBO")
    if pbo_sw == "off" or (pbo_sw != "force" and quirks["disable_pbo"]):
        pbo_ok = False
    else:
        pbo_ok = _probe_pbo_readback(ctx)

    if mrt_sw != "off" and not quirks["disable_r16f_mrt"] and _probe_fbo_format(ctx, ((4, "f2"), (4, "f1"), (1, "f2"))):
        color_dtype = "f2"
        pdepth_spec = (1, "f2")
        f16_mipmap = True
    elif mrt_sw != "off" and not quirks["disable_r16f_mrt"] and _probe_fbo_format(ctx, ((4, "f2"), (4, "f1"), (4, "f2"))):
        color_dtype = "f2"
        pdepth_spec = (4, "f2")
        f16_mipmap = True
    else:
        color_dtype = "f1"
        pdepth_spec = None
        f16_mipmap = False

    caps = {
        "gles": True,
        "renderer": renderer,
        "color_dtype": color_dtype,
        "pdepth_spec": pdepth_spec,
        "mobile_color_dtype": "f1",
        "mobile_pdepth_spec": mob_pd,
        "mobile_mediump": mob_mp,
        "pbo_ok": pbo_ok,
        "f16_mipmap": f16_mipmap,
        "quirks": list(quirks["matched"]),
    }
    _CAPS_CACHE[cid] = caps
    _LAST_CAPS = caps
    return caps


def register_context(ctx) -> None:
    """Track the active standalone Android GLES3 context for SDL2 flip handoff."""
    global _ACTIVE_GLES_CTX, _CTX_ACQUIRED
    if is_gles_context(ctx):
        _ACTIVE_GLES_CTX = ctx
        _CTX_ACQUIRED = True


def is_acquired() -> bool:
    """True when the standalone Android GLES3 context is currently bound."""
    return bool(_CTX_ACQUIRED and _ACTIVE_GLES_CTX is not None)


def ensure_acquired() -> bool:
    """Lazily bind the standalone Android GLES3 context before GL work.

    Returns True when the GLES context is active. Pure 2D frames never call
    this, avoiding two ``eglMakeCurrent()`` driver stalls per 2D frame.
    """
    global _CTX_ACQUIRED
    ctx = _ACTIVE_GLES_CTX
    if ctx is None:
        return False
    if not _CTX_ACQUIRED:
        ctx.__enter__()
        _CTX_ACQUIRED = True
    return True


def yield_to_display() -> bool:
    """Restore SDL2's window EGL context before pygame.display.flip().

    O(1) no-op returning False on pure 2D frames where ModernGL was not used.
    """
    global _CTX_ACQUIRED
    ctx = _ACTIVE_GLES_CTX
    if ctx is None or not _CTX_ACQUIRED:
        return False
    ctx.__exit__(None, None, None)
    _CTX_ACQUIRED = False
    return True


def reacquire_after_flip() -> None:
    """Make the standalone Android GLES3 EGL context current again."""
    ensure_acquired()
