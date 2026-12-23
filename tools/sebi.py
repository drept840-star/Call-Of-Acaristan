"""Sebi, a standalone devlog host on the game's normal cast rig.

python tools/sebi.py [--stills]  -> outputs/devlog_01/Sebi
The movie is straight-alpha QuickTime Animation, cut every three seconds.
"""

import argparse
import math
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "devlog_01" / "Sebi"
SIZE = 1080
TAKES = ("deadpan", "explaining", "really", "panic", "smug", "side_eye")
if __name__ == "__main__":
    os.environ.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402
import pygame  # noqa: E402
from cutscenes.cast3d import spec3d  # noqa: E402
from engine3d import EXPRESSIONS, GLRenderer, Humanoid, Light, Mesh, Renderer, box, v_add  # noqa: E402

# A separate local spec, passed through the exact same translator as the cast.
SEBI = dict(
    skin=(218, 157, 126),
    hair=(76, 49, 35),
    hair_style="fringe",
    coat=(19, 82, 66),
    trousers=(37, 44, 55),
    shoes=(28, 32, 37),
    sole=(210, 212, 205),
    neck="crew",
    iris=(78, 124, 150),
    brow=3,
)
FACES = dict(
    deadpan="neutral",
    explaining="neutral",
    really="stern",
    panic="surprised",
    smug="grin",
    side_eye="worried",
)


class Presenter(Humanoid):
    """Devlog close-ups use one silhouette for each jaw position."""

    def _face_parts(self):
        face, details, masked = super()._face_parts()
        exp = EXPRESSIONS.get(self._expression, EXPRESSIONS["neutral"])
        jaw = min(1.0, self._mouth_open + exp["mouth_open"])
        if masked or jaw <= 0.001:
            return face, details, masked
        # Drop all the default lip segments and the recessed opening. Keep
        # the upper face from the cast rig, including blinks and eyebrows.
        face = [mesh for mesh in face if max(v[1] for v in mesh.verts) > 0.09]
        width = (0.067 - 0.015 * jaw) * exp["mouth_w"]
        height = 0.010 + 0.035 * jaw
        flat = ("front", "left", "right", "top", "bottom")
        face.append(box(width, height, 0.004, (61, 26, 22),
                        center=(0, 0.066 - height / 2, 0.122), skip=flat))
        return face, details, masked


def presenter(expression, mouth):
    return Presenter(spec3d(SEBI, beanie=(218, 219, 218),
                            expression=expression, mouth_open=mouth))


def hat_trim():
    """Only these small details are added to the standard beanie and head."""
    m = Mesh()
    m.add(box(0.21, 0.145, 0.036, SEBI["hair"], center=(0, 0.15, -0.112)))
    for sign in (-1, 1):
        m.add(
            box(0.014, 0.063, 0.155, SEBI["hair"], center=(sign * 0.103, 0.179, -0.036))
        )
    m.add(box(0.235, 0.058, 0.254, (233, 234, 228), center=(0, 0.235, -0.003)))
    m.add(box(0.049, 0.05, 0.006, (29, 26, 34), center=(0, 0.236, 0.127)))
    for j, row in enumerate(("0111", "1000", "0110", "0001", "1110")):
        for i, bit in enumerate(row):
            if bit == "1":
                m.add(
                    box(
                        0.007,
                        0.007,
                        0.002,
                        (246, 181, 64),
                        center=((1.5 - i) * 0.007, 0.236 + (2 - j) * 0.007, 0.131),
                    )
                )
    for i, col in enumerate(((44, 94, 182), (251, 184, 63), (217, 64, 58))):
        m.add(box(0.006, 0.016, 0.004, col, center=(-0.027 - 0.006 * i, 0.22, 0.126)))
    for x, h in [
        (-0.087, 0.013),
        (-0.057, 0.006),
        (-0.027, 0.009),
        (0.003, 0.016),
        (0.033, 0.008),
        (0.063, 0.006),
        (0.093, 0.014),
    ]:
        m.add(box(0.03, h, 0.019, SEBI["hair"], center=(x, 0.207 - h / 2, 0.116)))
    return m


class Sebi:
    def __init__(self):
        self.r = Renderer(SIZE, SIZE)
        if not isinstance(self.r, GLRenderer):
            raise RuntimeError("The host shoot requires GL")
        self.r.light = Light(
            direction=(0.51, 0.59, 0.71),
            ambient=0.57,
            diffuse=0.56,
            sky=0.11,
            tint=(1, 0.98, 0.97),
        )
        self.surf = pygame.Surface((SIZE, SIZE))
        self.trim = hat_trim()
        self.rigs = {}

    def frame(self, take, t, full=False, yaw=0):
        k = 1 - math.exp(-7 * t) * (1 + 7 * t)
        beat = math.sin(t * 7)
        pose = dict(spine=1.5 + math.sin(t * 2), head_p=-2, head_y=0)
        mouth = 0
        if take == "explaining":
            pose.update(
                head_p=4 * beat,
                head_y=-8 * k,
                rsh_p=22 * k,
                rsh_r=13 * k,
                rel=(115 + 10 * beat) * k,
            )
            mouth = round((0.5 + 0.5 * math.sin(23 * t)) * 3) / 5
        elif take == "really":
            pose.update(spine_r=7 * k, head_y=13 * k, head_p=6 * k)
        elif take == "panic":
            pose.update(
                head_p=-9 * k,
                lsh_r=29 * k,
                rsh_r=29 * k,
                lel=139 * k,
                rel=139 * k,
                spine=-4 * k,
                head_y=beat * 6 * k,
            )
        elif take == "smug":
            pose.update(twist=-16 * k, head_y=12 * k, head_p=-8 * k)
        elif take == "side_eye":
            pose.update(head_y=-48 * k, head_p=2 * k)
        expression = "closed" if 1.8 < t < 1.91 else FACES[take]
        # GL templates include the spec. Discrete mouth shapes keep the cache bounded.
        key = expression, mouth
        if key not in self.rigs:
            self.rigs[key] = presenter(expression, mouth)
        rig = self.rigs[key]
        if full:
            self.r.set_camera((0, 1.14, 4.8), (0, 0.97, 0), 25.5)
        else:
            self.r.set_camera((0, 1.73, 2.2), (0, 1.59, 0), 24)
        self.r.begin()
        self.r.add_humanoid(rig, pose, (0, 0, 0), yaw, rifle_on=False)
        places, _, origin = rig.pose_world(pose, (0, 0, 0), yaw, rifle_on=False)
        _, _, rot, tr, *_ = next(part for part in places if part[1] == "head")
        m = Mesh()
        m.add(self.trim, rot, v_add(origin, tr))
        self.r.add_dynamic(
            m.verts, [(a, b, c, d, None, e) for a, b, c, d, e in m.faces]
        )
        self.r.flush(self.surf, bg=(255, 0, 255))
        buf = pygame.surfarray.array3d(self.surf).transpose(1, 0, 2)
        # Bright magenta is outside the character palette. Clear hidden RGB
        # too so editing apps can resample the edges without a pink fringe.
        # Also remove the rig's tinted ground shadow on the turntable.
        # Bloom near the white hat can brighten the green channel of the key.
        matte = (
            np.minimum(buf[:, :, 0], buf[:, :, 2]).astype(np.int16) - buf[:, :, 1] > 15
        )
        buf[matte] = 0
        return np.dstack((buf, (~matte).astype(np.uint8) * 255))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stills", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    pygame.init()
    host = Sebi()
    for take in TAKES:
        image = pygame.image.frombytes(
            host.frame(take, 0.79).tobytes(), (SIZE, SIZE), "RGBA"
        )
        pygame.image.save(image, str(OUT / (take + ".png")))
    for label, angle in (("front", 0), ("quarter", 32), ("back", 180)):
        image = pygame.image.frombytes(
            host.frame("deadpan", 0, True, angle).tobytes(), (SIZE, SIZE), "RGBA"
        )
        pygame.image.save(image, str(OUT / ("body_" + label + ".png")))
    if args.stills:
        return
    for stem, frames in (
        (
            "Sebi_CEO_alpha",
            (host.frame(take, i / 30) for take in TAKES for i in range(90)),
        ),
        (
            "Sebi_turntable_alpha",
            (host.frame("deadpan", 0, True, 2 * i) for i in range(180)),
        ),
    ):
        export(stem, frames)


def export(stem, frames):
    with subprocess.Popen(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgba",
            "-s",
            f"{SIZE}x{SIZE}",
            "-r",
            "30",
            "-i",
            "-",
            "-c:v",
            "qtrle",
            "-pix_fmt",
            "argb",
            str(OUT / (stem + ".mov")),
        ],
        stdin=subprocess.PIPE,
    ) as p:
        for frame in frames:
            p.stdin.write(frame.tobytes())
        p.stdin.close()
        if p.wait():
            raise RuntimeError("FFmpeg failed to export Sebi")


if __name__ == "__main__":
    main()
