"""Android EGL + OpenGL ES 3.0 backend for ModernGL."""
from __future__ import annotations

__version__ = "3.1.0"

_SUPPORTED = frozenset({"egl", "headless", "standalone", "default", "detect", "android"})


def _make_egl_factory():
    from glcontext import egl as _egl

    def _create_context(*args, **kwargs):
        return _egl.create_context(*args, **kwargs)

    return _create_context


def default_backend():
    return _make_egl_factory()


def get_backend_by_name(name: str):
    key = str(name or "").strip().lower()
    if key in _SUPPORTED:
        return _make_egl_factory()
    raise ValueError(f"Cannot find supported backend: {name!r}")
