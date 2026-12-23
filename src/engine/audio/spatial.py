"""engine.audio.spatial - unified 2D/3D positional audio and wall-occlusion queries."""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Callable, Sequence

from engine.collision import ray_aabb

from .bank import SoundBank

__all__ = [
    "Listener",
    "SpatialResult",
    "ray_occluded",
    "solve_spatial",
    "play_spatial",
]

Vec3 = tuple[float, float, float]


def _vec3(v: Sequence[float]) -> Vec3:
    if len(v) == 2:
        return (float(v[0]), 0.0, float(v[1]))
    return (float(v[0]), float(v[1]), float(v[2]))


def _norm3(v: Vec3) -> Vec3:
    m = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if m <= 1e-8:
        return (0.0, 0.0, 1.0)
    return (v[0] / m, v[1] / m, v[2] / m)


@dataclass(frozen=True, slots=True)
class Listener:
    """Oriented 3D (or top-down 2D mapped onto XZ) audio listener."""

    pos: Vec3
    right: Vec3 = (1.0, 0.0, 0.0)
    up: Vec3 = (0.0, 1.0, 0.0)
    fwd: Vec3 = (0.0, 0.0, 1.0)

    @classmethod
    def topdown(cls, x: float, y: float, yaw_deg: float = 0.0) -> "Listener":
        """Create a listener from 2D screen/world ``(x, y)`` (+X right, +Y down)."""
        rad = math.radians(float(yaw_deg))
        c, s = math.cos(rad), math.sin(rad)
        return cls(
            pos=(float(x), 0.0, float(y)),
            right=(c, 0.0, s),
            up=(0.0, 1.0, 0.0),
            fwd=(s, 0.0, -c),
        )

    @classmethod
    def from_camera(cls, pos: Sequence[float], right: Sequence[float],
                    up: Sequence[float], fwd: Sequence[float]) -> "Listener":
        return cls(
            pos=_vec3(pos),
            right=_norm3(_vec3(right)),
            up=_norm3(_vec3(up)),
            fwd=_norm3(_vec3(fwd)),
        )


@dataclass(frozen=True, slots=True)
class SpatialResult:
    audible: bool
    gain: float
    pan: float
    left: float
    right: float
    dist: float
    occluded: float


def ray_occluded(src: Sequence[float], dst: Sequence[float], *,
                 box_world: Any = None,
                 boxes: Sequence[Sequence[float]] = (),
                 occluder_fn: Callable[[Vec3, Vec3], float | bool] | None = None,
                 slack: float = 0.2) -> float:
    """Return occlusion factor in ``0..1`` between ``src`` and ``dst``."""
    a = _vec3(src)
    b = _vec3(dst)
    if occluder_fn is not None:
        val = occluder_fn(a, b)
        return max(0.0, min(1.0, float(val)))
    if box_world is not None and box_world.segment_blocked(a, b, slack=slack):
        return 1.0
    if boxes:
        dx, dy, dz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        dist = math.sqrt(dx * dx + dy * dy + dz * dz)
        if dist > 1e-6:
            u = (dx / dist, dy / dist, dz / dist)
            for bx in boxes:
                t = ray_aabb(a, u, bx[:3], bx[3:])
                if t is not None and t < dist - slack:
                    return 1.0
    return 0.0


def solve_spatial(source_pos: Sequence[float], listener: Listener, *,
                  max_dist: float = 35.0,
                  ref_dist: float = 3.0,
                  rolloff: str = "linear",
                  min_gain: float = 0.0,
                  occlusion: float = 0.0,
                  occlude_attenuation: float = 0.45) -> SpatialResult:
    """Compute distance attenuation, stereo pan, and occlusion scaling."""
    src = _vec3(source_pos)
    dx = src[0] - listener.pos[0]
    dy = src[1] - listener.pos[1]
    dz = src[2] - listener.pos[2]
    dist = math.sqrt(dx * dx + dy * dy + dz * dz)
    md = max(1e-4, float(max_dist))
    if dist >= md:
        return SpatialResult(False, 0.0, 0.0, 0.0, 0.0, dist, float(occlusion))

    if rolloff == "inverse":
        ref = max(0.1, float(ref_dist))
        # Normalized inverse distance reaching 0 smoothly at max_dist.
        raw = ref / max(ref, dist)
        taper = max(0.0, 1.0 - (dist / md) ** 2)
        atten = max(0.0, min(1.0, raw * taper))
    else:
        atten = max(0.0, 1.0 - dist / md)

    occ = max(0.0, min(1.0, float(occlusion)))
    occ_mul = 1.0 - occ * (1.0 - max(0.0, min(1.0, float(occlude_attenuation))))
    gain = max(float(min_gain), atten * occ_mul)
    gain = max(0.0, min(1.0, gain))

    if dist <= 1e-5:
        pan = 0.0
    else:
        ux, uy, uz = dx / dist, dy / dist, dz / dist
        rx, ry, rz = listener.right
        dot_r = ux * rx + uy * ry + uz * rz
        # Blend near-field panning down smoothly so overlapping sources stay centered.
        near = min(1.0, dist / max(0.25, float(ref_dist) * 0.5))
        pan = max(-1.0, min(1.0, dot_r * near))

    left = gain * min(1.0, 1.0 - pan)
    right = gain * min(1.0, 1.0 + pan)
    return SpatialResult(gain > 1e-4, gain, pan, left, right, dist, occ)


def play_spatial(bank: SoundBank, name: str, source_pos: Sequence[float], listener: Listener, *,
                 volume: float = 1.0,
                 max_dist: float | None = None,
                 ref_dist: float = 3.0,
                 rolloff: str = "linear",
                 bus: str | None = None,
                 box_world: Any = None,
                 boxes: Sequence[Sequence[float]] = (),
                 occluder_fn: Callable[[Vec3, Vec3], float | bool] | None = None,
                 occlude_attenuation: float = 0.45,
                 now_s: float | None = None) -> Any:
    """Solve 2D/3D spatialization (+ optional occlusion) and play via ``SoundBank``."""
    spec = bank.spec(name)
    md = spec.max_dist if max_dist is None else float(max_dist)
    occ = ray_occluded(
        source_pos, listener.pos,
        box_world=box_world, boxes=boxes, occluder_fn=occluder_fn,
    )
    res = solve_spatial(
        source_pos, listener,
        max_dist=md, ref_dist=ref_dist, rolloff=rolloff,
        occlusion=occ, occlude_attenuation=occlude_attenuation,
    )
    if not res.audible:
        return None
    return bank.play(
        name, volume=float(volume) * res.gain, pan=res.pan,
        bus=bus, now_s=now_s,
    )
