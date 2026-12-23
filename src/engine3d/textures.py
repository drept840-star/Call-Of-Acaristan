"""engine3d.textures - pixel textures on world faces.

A face is textured by giving it a ``Tex`` colour in place of a plain RGB
tuple: ``box(2, 1, 2, tex("crate"))``. A Tex is still an (r, g, b) tuple, so
every path that only reads colours keeps working. The GL backend also reads
``.tex`` and multiplies the face by the texture; the software backend draws
the plain colour, which is the texture's average.

Textures are ``SIZE`` x ``SIZE`` PNGs in ``assets/tex3d/<name>.png``. They
are tiled in world space at a fixed texel density (``density`` texels per
metre), so a texture keeps its pixel size on every face whatever the face's
size. The GL backend works out the UVs itself (see ``gl._tex_frame``).

Each texture is stored divided by its own mean, and a face's colour is that
mean: the face is lit as usual and the shader multiplies the result by
texel / mean, which gives back the texel. ``like=`` scales the mean to
another colour's brightness, so swapping a flat colour for a texture keeps
the scene's exposure; ``tint=True`` keeps that colour outright, for painted
surfaces where the texture only adds its pattern. A tinted face reads the
texture's light and dark only (a greyscale copy of the layer): its hue
multiplied over paint turned a yellow barrel's rust patches green.

A texture can also glitter (``_GLITTER``): the GL shader flashes a few of its
texels when they mirror the key or a lamp pool into the camera, scaled by the
renderer's ``glitter``. Only snow does.
"""
import os
import sys

import numpy as np
import pygame

from engine.assets import load_image

__all__ = ["Tex", "tex", "version", "stack", "mat_stack", "glitter", "reflectivity", "bump", "specular", "wind", "SIZE"]

SIZE = 64
DENSITY = 32.0                      # default texels per metre: a tile is 2 m
# Textures drawn at another scale: snow at half the detail, so its drifts
# still read across a yard instead of melting into mip grey; character cloths
# and gear at 48..64 texels/m so 1 texel (~1.6-2.1 cm) matches nearby walls.
_DENSITY = {
    "snow": 16.0, "snow_trod": 16.0,
    "char_cloth": 36.0, "char_gear": 42.0, "char_metal": 52.0,
    "char_hair": 52.0, "char_skin": 44.0,
}
# Glitter per texture: fresh snow sparkles, trodden snow a little.
_GLITTER = {"snow": 1.0, "snow_trod": 0.35}
# Pattern contrast per texture (1 = as painted): the cracked concrete read as grain.
_CONTRAST = {
    "concrete": 0.55, "stucco": 0.30, "ashlar": 0.55,
    "char_cloth": 1.10, "char_gear": 1.12, "char_metal": 0.95,
    "char_hair": 0.96, "char_skin": 0.34,
}
# Specular / wet-floor reflection base per texture.
_REFL = {
    "pavement": 0.55,
    "concrete": 0.36,
    "m7_tile": 0.58,
    "m7_stone": 0.24,
    "metal_rib": 0.22,
    "steel": 0.28,
    "snow_trod": 0.14,
    "snow": 0.08,
}
# Micro-normal bump relief strength per texture (0 = flat, ~0.5 = deep relief).
_BUMP = {
    "brick": 0.45,
    "m7_bark": 0.50,
    "m7_stone": 0.42,
    "ashlar": 0.36,
    "metal_rib": 0.48,
    "m7_tin": 0.44,
    "m7_barnboard": 0.34,
    "m7_plank": 0.28,
    "m7_tile": 0.26,
    "crate": 0.30,
    "boxcar": 0.28,
    "rust": 0.34,
    "concrete": 0.24,
    "pavement": 0.22,
    "stucco": 0.18,
    "ballast": 0.38,
    "sleeper": 0.32,
    "m7_furrow": 0.32,
    "m7_gravel": 0.34,
    "m7_dirt": 0.22,
    "snow": 0.14,
    "snow_trod": 0.22,
    "steel": 0.16,
    "vault": 0.20,
    "char_cloth": 0.34,
    "char_gear": 0.38,
    "char_metal": 0.26,
    "char_hair": 0.30,
    "char_skin": 0.08,
}
_DEFAULT_BUMP = 0.16
# Dry / metallic specular strength per texture (separate from wet-floor _REFL).
_SPEC = {
    "steel": 0.55,
    "metal_rib": 0.46,
    "m7_tin": 0.44,
    "vault": 0.38,
    "boxcar": 0.26,
    "m7_tile": 0.30,
    "pavement": 0.18,
    "m7_stone": 0.14,
    "snow": 0.16,
    "snow_trod": 0.14,
    "concrete": 0.10,
    "rust": 0.12,
    "m7_dirt": 0.02,
    "m7_grass": 0.02,
    "m7_hay": 0.02,
    "m7_bark": 0.03,
    "m7_leaf": 0.04,
    "char_cloth": 0.06,
    "char_gear": 0.26,
    "char_metal": 0.52,
    "char_hair": 0.16,
    "char_skin": 0.12,
}
_DEFAULT_SPEC = 0.05
# Vertex wind-sway weight per texture (foliage/grass/straw sway in wind).
_WIND = {
    "m7_leaf": 1.0,
    "m7_hay": 0.22,
}

_names = {}                         # name -> layer
_layers = []                        # [(name, ratio float16 (SIZE, SIZE, 3), mean)]
_mat_layers = []                    # [uint8 (SIZE, SIZE, 3): R=Height, G=Roughness, B=AO]
_uvk = []                           # layer -> density / SIZE (tiles per metre)
_glit = []                          # layer -> glitter strength
_refl = []                          # layer -> reflectivity strength
_bump = []                          # layer -> micro-normal bump strength
_spec = []                          # layer -> dry/metallic specular strength
_wind = []                          # layer -> foliage wind-sway strength
_version = 0


class Tex(tuple):
    """An (r, g, b) colour that also names a texture layer (``.tex``) and its
    tiling (``.uvk``, tiles per metre)."""

    def __new__(cls, rgb, layer, uvk):
        t = tuple.__new__(cls, (int(rgb[0]), int(rgb[1]), int(rgb[2])))
        t.tex = layer
        t.uvk = uvk
        return t

    def with_rgb(self, rgb):
        """The same texture on another colour (a lit or dimmed copy)."""
        return Tex(rgb, self.tex, self.uvk)


def _root():
    base = getattr(sys, "_MEIPASS", os.path.abspath("."))
    path = os.path.join(base, "assets", "tex3d")
    if os.path.isdir(path):
        return path
    repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(repo, "assets", "tex3d")


def _load_mat(name, rgb):
    mpath = os.path.join(_root(), name + "_m.png")
    if os.path.exists(mpath):
        mimg = load_image(mpath)
        if mimg.get_bytesize() < 3:
            mimg = mimg.convert(24)
        if mimg.get_size() != (SIZE, SIZE):
            mimg = pygame.transform.scale(mimg, (SIZE, SIZE))
        return np.asarray(pygame.surfarray.array3d(mimg), dtype=np.uint8).transpose(1, 0, 2)
    luma = np.clip(rgb @ np.array([0.299, 0.587, 0.114]), 0.0, 255.0)
    out = np.empty((SIZE, SIZE, 3), dtype=np.uint8)
    out[:, :, 0] = luma.astype(np.uint8)
    out[:, :, 1] = int(round((1.0 - min(0.85, _SPEC.get(name, _DEFAULT_SPEC) * 1.4)) * 255.0))
    out[:, :, 2] = np.clip(200.0 + luma * (55.0 / 255.0), 0.0, 255.0).astype(np.uint8)
    return out


def _load(name, density, mono=False):
    path = os.path.join(_root(), name + ".png")
    if not os.path.exists(path):
        return None
    img = load_image(path)
    if img.get_bytesize() < 3:
        img = img.convert(24)
    if img.get_size() != (SIZE, SIZE):
        img = pygame.transform.scale(img, (SIZE, SIZE))
    rgb = np.asarray(pygame.surfarray.array3d(img), dtype=np.float64).transpose(1, 0, 2)
    mat_rgb = _load_mat(name, rgb)
    if mono:
        rgb = np.repeat((rgb @ np.array([0.299, 0.587, 0.114]))[..., None], 3, axis=2)
    mean = np.maximum(rgb.reshape(-1, 3).mean(axis=0), 1.0)
    k = _CONTRAST.get(name, 1.0)
    if k != 1.0:
        rgb = mean + (rgb - mean) * k
    global _version
    key = name + "/tint" if mono else name
    layer = len(_layers)
    _layers.append((key, (rgb / mean).astype(np.float16), tuple(mean)))
    _mat_layers.append(mat_rgb)
    _uvk.append(float(density) / SIZE)
    _glit.append(_GLITTER.get(name, 0.0))
    _refl.append(_REFL.get(name, 0.0))
    _bump.append(_BUMP.get(name, _DEFAULT_BUMP))
    _spec.append(_SPEC.get(name, _DEFAULT_SPEC))
    _wind.append(_WIND.get(name, 0.0))
    _names[key] = layer
    _version += 1
    return layer


def tex(name, like=None, density=None, tint=False):
    """The colour a face takes to show texture ``name``.

    ``like``: an RGB colour whose brightness the face keeps (its hue still
    comes from the texture); with ``tint`` the face keeps ``like`` itself.
    ``density`` (texels per metre) only counts on a texture's first use.
    A missing texture gives back ``like`` (or grey)."""
    tint = tint and like is not None
    layer = _names.get(name + "/tint" if tint else name)
    if layer is None:
        if density is None:
            density = _DENSITY.get(name, DENSITY)
        layer = _load(name, density, mono=tint)
        if layer is None:
            return tuple(like) if like is not None else (128, 128, 128)
    if tint:
        return Tex(like, layer, _uvk[layer])
    mean = _layers[layer][2]
    rgb = mean
    if like is not None:
        y_like = 0.299 * like[0] + 0.587 * like[1] + 0.114 * like[2]
        y_mean = 0.299 * mean[0] + 0.587 * mean[1] + 0.114 * mean[2]
        k = y_like / max(y_mean, 1e-6)
        rgb = tuple(min(255.0, c * k) for c in mean)
    return Tex(tuple(round(c) for c in rgb), layer, _uvk[layer])


def version():
    """Bumps whenever a texture is added: the GL backend re-uploads then."""
    return _version


def glitter():
    """Glitter strength per layer, in layer order."""
    return tuple(_glit)


def reflectivity():
    """Reflectivity base per layer, in layer order."""
    return tuple(_refl)


def bump():
    """Micro-normal bump strength per layer, in layer order."""
    return tuple(_bump)


def specular():
    """Dry/metallic specular strength per layer, in layer order."""
    return tuple(_spec)


def wind():
    """Foliage wind-sway strength per layer, in layer order."""
    return tuple(_wind)


def stack():
    """All layers as one float16 array (L, SIZE, SIZE, 3), or None."""
    if not _layers:
        return None
    return np.stack([ratio for _, ratio, _ in _layers])


def mat_stack():
    """All paired material maps as one uint8 array (L, SIZE, SIZE, 3): (Height, Roughness, AO)."""
    if not _mat_layers:
        return None
    return np.stack(_mat_layers)