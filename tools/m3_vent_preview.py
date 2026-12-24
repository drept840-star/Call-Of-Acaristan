"""Capture M3's vent crawl: python tools/m3_vent_preview.py [--backend software] [--sheet]."""
import argparse
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
TIMES = {"vent_shaft": (0, 300, 600, 900, 1200, 1500, 1900, 2200, 2500, 2800, 3100, 3500,
                        3700, 4200, 4700, 5200),
         "vent_exit": (0, 400, 650, 950, 1500, 2300, 2950, 3400, 4100, 4400, 4600, 4850,
                       5050, 5300, 6900, 12000)}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--backend", choices=("gl", "software"), default="gl")
    ap.add_argument("--sheet", action="store_true", help="one contact sheet per scene")
    args = ap.parse_args()
    os.environ.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy",
                      ACARISTAN_RENDERER=args.backend, ACARISTAN_CUTSCENE3D="1", ACA_FREEZE="1")
    sys.path.insert(0, str(ROOT / "src"))
    import pygame
    from cutscenes import m3vent3d as film
    out = ROOT / "shots" / "m3_vent" / args.backend
    out.mkdir(parents=True, exist_ok=True)
    surf = pygame.Surface((1000, 700))
    for scene, times in TIMES.items():
        sheet = pygame.Surface((4 * 500, 4 * 250))
        for i, t in enumerate(times):
            if not film.draw(scene, surf, t):
                raise RuntimeError(f"{scene}: {film._cache['err']!r}")
            if args.sheet:
                crop = surf.subsurface((0, film.TOP, 1000, film.BOTTOM - film.TOP))
                sheet.blit(pygame.transform.smoothscale(crop, (496, 246)),
                           (i % 4 * 500, i // 4 * 250))
            else:
                pygame.image.save(surf, str(out / f"{scene}_{t:05d}.png"))
        if args.sheet:
            pygame.image.save(sheet, str(out / f"{scene}_sheet.png"))
    print(f"M3 VENT: OK ({film._cache['renderer'][0].backend}): {out}")


if __name__ == "__main__":
    main()
