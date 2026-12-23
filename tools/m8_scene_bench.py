"""Sample actual M8 update + draw on each quality tier. No save or settings writes."""
import argparse
import os
from pathlib import Path
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=90)
    parser.add_argument("--shots", action="store_true")
    parser.add_argument("--software", action="store_true")
    args = parser.parse_args()
    if args.software:
        os.environ["ACARISTAN_RENDERER"] = "software"
    import pygame
    pygame.init()
    from core.config import WIDTH, HEIGHT
    from core.state import STATE
    from missions.m8.duty import mansion3d as house
    from missions.m8.revenge import trap3d as road
    from missions.m8 import director
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    STATE.dt = 1/60
    out = ROOT / "build" / "m8_director"
    if args.shots:
        out.mkdir(exist_ok=True, parents=True)
    for level in (2, 1, 0):
        for name, cls, cp in (("drive", house.MansionScene, 0),
                              ("hall", house.MansionScene, 1),
                              ("gallery", house.MansionScene, 2),
                              ("plaza", road.TrapScene, 1),
                              ("memory", road.TrapScene, 0)):
            scene = cls()
            scene._active = True
            scene._setup(cp)
            scene.detail = level
            if name == "hall":
                scene.pz = 7.3
            if name == "plaza":
                scene.px, scene.pz = -44, 4
                scene.yaw = scene.body_yaw = 0
                scene._begin_wave(2)
            scene._warm()
            keys = pygame.key.get_pressed()
            samples = []
            for frame in range(12 + max(2, args.frames)):
                start = time.perf_counter()
                scene.update(keys)
                scene.draw(screen)
                ms = (time.perf_counter()-start)*1000
                if frame >= 12:
                    samples.append(ms)
                if args.shots and level == 2 and frame == 12+args.frames//2:
                    pygame.image.save(screen, out / (name+".png"))
            r = (house.MS if cls is house.MansionScene else road.S3).renderer()[0]
            print(f"{r.backend} {director.BUFFERS[level]} {name:8}  "
                  f"median {statistics.median(samples):5.2f} ms  "
                  f"p95 {sorted(samples)[int(0.95*len(samples))]:5.2f} ms", flush=True)
    pygame.quit()


if __name__ == "__main__":
    main()
