"""Reference boards of every pose, face and walk: python -m tools.shorts_kit.sheet [character]"""
import sys

import cv2
import numpy as np

from . import cast, gfx

OUT = gfx.ROOT / "outputs/Meanwhile/kit"
FACES = ("neutral", "smile", "grin", "smug", "stern", "angry", "sad", "worried", "surprised", "closed", "yell")


def tile(who, pose, face="neutral", jaw=0.0, close=False, yaw=0, gaze=0, name=""):
    h = cast.rig(who, face, jaw, gaze)
    p = cast.pose(h, pose)
    joints = h.pose_world(p, (0, 0, 0), yaw, False)[1]
    if close:
        x, y, z = joints["head"]
        gfx.camera((x + .25, y + .05, z + 1.5), (x, y, z), 26, fog=(60, 72, 92))
        gfx.light((x, y, z), lum=1.1)
    else:
        gfx.camera((1.1, 1.35, 3.6), (0, .98, 0), 40, fog=(60, 72, 92))
        gfx.light((0, 1.2, 0), lum=1.1)
    m = gfx.Mesh()
    gfx.block(m, 0, -.05, 0, 8, .1, 8, (92, 98, 112))
    gfx.put(m)
    joints = gfx.R.add_humanoid(h, p, (0, 0, 0), yaw, rifle_on=False)
    if who == "sebi":
        M, o = cast._frames(h, p, yaw=yaw)[0]["head"]
        gfx.put(gfx.Mesh().add(cast.beanie(), M, o))
    a = gfx.shoot((60, 72, 92))
    a = a.copy()
    cv2.putText(a, name or str(pose), (12, a.shape[0] - 16), 0, .9, (255, 240, 200), 2, cv2.LINE_AA)
    return a


def moves(who, style, count=14, far=2.4):
    """One walk as a film strip seen from the side, with floor marks to show a sliding foot."""
    end, out = (far, 0, 0), []
    total = cast.steps(who, (0, 0, 0), end, None, style)[-1]
    for k in range(count):
        pos, yaw, p = cast.walk(who, total * k / (count - 1), (0, 0, 0), end, None, style)
        gfx.camera((pos[0], 1.1, 3.4), (pos[0], .9, 0), 40, fog=(60, 72, 92))
        gfx.light((pos[0], 1.2, 0), lum=1.1)
        m = gfx.Mesh()
        gfx.block(m, 1, -.05, 0, 12, .1, 8, (92, 98, 112))
        for j in range(-4, 16):
            gfx.block(m, j * .25, .002, .3, .02, .004, .3, (240, 200, 80))
        gfx.put(m)
        gfx.R.add_humanoid(cast.rig(who), p, pos, yaw, rifle_on=False)
        out.append(gfx.shoot((60, 72, 92)).copy())
    return out


def board(tiles, cols):
    while len(tiles) % cols:
        tiles.append(np.zeros_like(tiles[0]))
    return np.vstack([np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)])


def main(who="alex"):
    OUT.mkdir(parents=True, exist_ok=True)
    gfx.size(300, 400)
    for name, a in (("poses", board([tile(who, p) for p in cast.KIT_POSES], 7)),
                    ("faces", board([tile(who, "relax", f, j, True, name=f"{f} {j}") for f in FACES for j in (0.0, .5, 1.0)], 9)),
                    ("walks", board([t for g in cast.GAITS for t in moves(who, g)], 14))):
        cv2.imwrite(str(OUT / f"{who}_{name}.jpg"), a[:, :, ::-1], [cv2.IMWRITE_JPEG_QUALITY, 90])
        print(OUT / f"{who}_{name}.jpg")


if __name__ == "__main__":
    main(*sys.argv[1:])
