"""Capture M3's lift ride into the archives: python tools/m3_archives_preview.py [--backend software]."""
import argparse
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--backend", choices=("gl", "software"), default="gl")
    args = ap.parse_args()
    os.environ.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy",
                      ACARISTAN_RENDERER=args.backend, ACARISTAN_CUTSCENE3D="1", ACA_FREEZE="1")
    sys.path.insert(0, str(ROOT / "src"))
    import pygame
    from cutscenes import m3archives3d as film
    enter, join, reveal = film.SCENES
    d = film.DOORS_AT
    sheets = {"ride": [(enter, t) for t in (0, 600, 1400, 2400)] +
                      [(join, t) for t in (0, 1500, 2900, 4000, 4900, 5700, 6400, 9000)],
              "doors": [(join, d + t) for t in (0, 500, 800, 1100, 1500, 1900, 2300, 2800, 3300, 3900, 4600, 9000)],
              "reveal": [(reveal, t) for t in (0, 700, 1100, 1700, 2250, 2450, 2900, 3700, 4500, 5000, 5600, 6800)]}
    out = ROOT / "shots" / "m3_archives" / args.backend
    out.mkdir(parents=True, exist_ok=True)
    surf = pygame.Surface((1000, 700))
    for name, frames in sheets.items():
        sheet = pygame.Surface((3 * 660, 4 * 304))
        for i, (scene, t) in enumerate(frames):
            if not film.draw(scene, surf, t):
                raise RuntimeError(f"{scene} {t}: {film._cache['err']!r}") from film._cache["err"]
            pygame.image.save(surf, str(out / f"{name}_{t:05d}.png"))
            crop = surf.subsurface((0, film.TOP, 1000, film.BOTTOM - film.TOP))
            sheet.blit(pygame.transform.smoothscale(crop, (656, 300)), (i % 3 * 660, i // 3 * 304))
        pygame.image.save(sheet, str(out / f"{name}_sheet.png"))
    print(f"M3 ARCHIVES: OK ({film._cache['sets']['lift'][0].backend}): {out}")


if __name__ == "__main__":
    main()
