"""The closing shot every Short can share: two Sebis pop up under the devlog thumbnail."""
import math

import cv2
import numpy as np
import pygame

from . import gfx
from .gfx import ease

POSTER = gfx.ROOT / "outputs/devlog_01/YouTube/Thumbnail.jpg"
SKIN = (222, 178, 146)


def _poster(corners):
    """Paint the thumbnail over the card. corners: 1080-wide pixels, clockwise from top left."""
    art = cv2.imread(str(POSTER))[:, :, ::-1]

    def draw(pic):
        a = pygame.surfarray.array3d(pic).transpose(1, 0, 2).copy()
        h, w = art.shape[:2]
        to = np.float32(corners) * a.shape[1] / 1080
        small = cv2.resize(art, None, fx=.6 * a.shape[1] / 1080, fy=.6 * a.shape[1] / 1080, interpolation=cv2.INTER_AREA)
        h, w = small.shape[:2]
        M = cv2.getPerspectiveTransform(np.float32([(0, 0), (w, 0), (w, h), (0, h)]), to)
        cv2.warpPerspective(small, M, (a.shape[1], a.shape[0]), dst=a, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_TRANSPARENT)
        pygame.surfarray.blit_array(pic, a.transpose(1, 0, 2))
    return draw


def add(short, take="../02_Enemy/12", seconds=3.2):
    """Append the outro. The default take is the creator's own "Anyways" line from Short 02."""
    @short.shot("outro", seconds, still=.6, allow=("stiff", "skate", "jump_cut", "same_pose", "speaker_unseen", "caption_face"))     # the second one pops up past the caption
    def outro(f):
        X, Z = .95, .4
        f.camera((X, 1.52, Z + 2.5), (X, 1.5, Z), 32)
        f.depot()
        y = 2.13 + .9 * (1 - ease(f.u, 0, .3)) + .02 * math.sin(5 * f.u)
        w, h, z = .93, .523, Z + .18
        gfx.block(f.m, X, y, z - .03, w + .05, h + .05, .03, (112, 76, 48))
        f.overlays.append(_poster([f._pixels((X + a * w / 2, y + b * h / 2, z)) for a, b in ((1, 1), (-1, 1), (-1, -1), (1, -1))]))
        for n in (0, 1):       # the first one talks and points up, the second points down at the link
            up = ease(f.u, .05 + .4 * n, .4 + .4 * n)
            x, low = (X - .27, -.36) if n else (X + .24, -.17)
            low -= 1.9 * (1 - up)
            wag = .025 * math.sin(9 * f.u)
            tip = (x + .3, low + 1.04 + wag, Z + .62) if n else (x - .33, low + 1.72 + wag, Z + .24)
            f.actor("sebi", (x, low, Z + .3 * n), 0, ("relax", dict(head_y=16 if n else -14, head_p=8 if n else -8, spine_r=4 * math.sin(6 * f.u))),
                    "neutral" if n else "smile", reach={"r" if n else "l": tip}, id=f"sebi{n}", jaw=0 if n else None,
                    touch=("sebi0", "sebi1"))
            gfx.post(f.m, tip, (tip[0] + .02, tip[1] + (-.17 if n else .17), tip[2] + .05), .045, SKIN)
    short.line(take, "outro", .35, "Anyways,/I made a game./It's down here.", "În fine,/am făcut un joc./E aici, jos.", who="sebi")
    short.sfx("outro", .05, "melee_swing", .25, .2)
    short.sfx("outro", .45, "melee_swing", .2, .2)


def tune(m, at):
    """The bouncy closing tune, for an episode's score. at: its SHORT.when."""
    for k in range(18):
        t = at("outro", .15 * k)
        m.note(t, (72, 76, 79, 76, 74, 77, 81, 77, 76, 79, 84, 79, 77, 81, 79, 77, 74, 71)[k], .16, .15)
        if k % 2 == 0:
            m.note(t, (48, 55, 50, 55, 48, 55, 50, 43, 43)[k // 2], .22, .24)
            (m.kick if k % 4 == 0 else m.snare)(t, .3 if k % 4 == 0 else .16)
    m.chord(at("outro", 2.7), (48, 60, 64, 67, 72), .45, .13)
    m.kick(at("outro", 2.7), .4)
