"""Walk the rebuilt Route 12 (missions.m8.revenge.route12) as Biribel.

    python tools/m8_walk.py            a window: WASD, mouse, Shift to run
    python tools/m8_walk.py --shots    PNGs of the fixed views -> outputs/m8_route12

E at the ladder climbs it, E on the deck beside it goes back down.  Q / R turn
the morning back and forward, F the floodlights, T the big signs, V shows
Vasile, P saves a picture, Esc quits.
"""
import math
import os
import sys

SHOTS = "--shots" in sys.argv
if SHOTS:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
if "--software" in sys.argv:
    os.environ["ACARISTAN_RENDERER"] = "software"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
os.chdir(ROOT)

import pygame  # noqa: E402

OUT = "outputs/m8_route12"
CLIMB_S = 9.0
# name: eye, target, fov, morning, floodlights, signs up, Biribel (x, y, z, yaw) or None, Vasile
VIEWS = {
    "01_start": ((-3.9, 2.1, -0.2), (-1.4, 1.7, 20), 62, 0.12, False, True, (-3.0, 0, 4.4, 0), False),
    "02_floodlights": ((-3.9, 2.1, -0.2), (-1.4, 1.7, 20), 62, 0.12, True, True, (-3.0, 0, 4.4, 0), False),
    "03_plaza": ((2.5, 2.0, -24), (0, 3.4, 0), 60, 0.12, False, True, (0, 0, -14, 0), False),
    "04_barrier": ((1.0, 1.3, 11.4), (-3.2, 0.5, 6.2), 52, 0.5, False, True, (-3.0, 0, 4.4, 0), False),
    "05_road_red": ((-1, 2.2, 22), (1, 3.6, 57), 62, 0.5, False, True, (-0.6, 0, 26, 0), False),
    "06_under_the_bridge": ((4, 1.8, 46), (6.5, 4.6, 57), 66, 0.7, False, True, (6.2, 0, 50.5, 20), False),
    "07_signs_down": ((-4, 2.2, 34), (-2, 3.6, 57), 62, 0.8, False, False, (-2.4, 0, 38, 0), False),
    "08_catwalk_sunrise": ((8.6, 8.6, 57.0), (-2, 7.6, 57.2), 62, 1.0, False, False, None, True),
    "09_from_the_catwalk": ((4.4, 8.25, 58.5), (0.6, 1.8, 6), 60, 0.3, False, True, None, False),
    "10_guard_yard": ((12, 2.0, 5), (27, 3.6, 30), 62, 0.5, False, True, (13.2, 0, 12, 40), False),
    "11_south_road": ((3.0, 2.0, -60), (0, 2.0, -200), 60, 0.3, False, True, None, False),
    "12_sun_up": ((-3.9, 2.1, 12), (-5.0, 3.4, 57), 62, 1.0, False, False, (-3.0, 0, 16.6, 0), False),
}


def _cast(r, at, yaw, vasile, t, pose=None):
    from core.outfits import OUTFIT_GUARD
    from cutscenes import m6world3d as w, m8films as films
    from engine3d import POSES
    from missions.m8.revenge import route12 as S
    if at:
        w.actor(r, ("biribel", OUTFIT_GUARD), pose or dict(POSES["ready"]), at, yaw, t, seed=93, amp=0.25, rifle_on=True, flags=("shotgun",))
    if vasile:
        films._vasile(r, dict(POSES["stand"]), 180, t, pos=S.VASILE_AT)


def shots(screen):
    from missions.m8.revenge import route12 as S
    os.makedirs(OUT, exist_ok=True)
    for name, (eye, tgt, fov, k, floods, signs, biri, vasile) in VIEWS.items():
        r = S.frame(eye, tgt, fov, k=k, floods=floods, signs=signs)
        _cast(r, biri and biri[:3], biri[3] if biri else 0.0, vasile, 0)
        S.present(r, screen)
        pygame.image.save(screen, f"{OUT}/{name}.png")
        print(f"{OUT}/{name}.png")


def walk(screen):
    from engine.anim import LayeredAnimState
    from engine3d import POSES
    from core.outfits import OUTFIT_GUARD
    from cutscenes import m6world3d as w
    from missions.m8.revenge import route12 as S, set3d as S3
    world, clock = S.World(), pygame.time.Clock()
    font = pygame.font.SysFont("consolas", 16)
    x, y, z = S.START_AT
    yaw = body = 0.0
    pitch, k, floods, signs, vasile = -3.0, 0.12, False, True, False
    vel, climb, t = (0.0, 0.0), None, 0.0
    anim = LayeredAnimState(yaw_deg=0.0, y0=0.0, stride_gain=1.9)
    hum = w.hum(("biribel", OUTFIT_GUARD), flags=("shotgun",))
    pygame.mouse.set_visible(False)
    pygame.event.set_grab(True)
    pygame.mouse.get_rel()
    while True:
        dt = min(0.05, clock.tick(60) / 1000.0)
        t += dt
        near = math.hypot(x - S.LADDER_X, z - S.LADDER_Z) < 1.6
        for e in pygame.event.get():
            if e.type == pygame.QUIT or (e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE):
                return
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_e and near and climb is None:
                    climb = (0.0, 1) if y < 1.0 else (1.0, -1)
                elif e.key == pygame.K_f:
                    floods = not floods
                elif e.key == pygame.K_t:
                    signs = not signs
                elif e.key == pygame.K_v:
                    vasile = not vasile
                elif e.key == pygame.K_p:
                    os.makedirs(OUT, exist_ok=True)
                    pygame.image.save(screen, f"{OUT}/walk_{int(t * 10):05d}.png")
        mx, my = pygame.mouse.get_rel()
        yaw, pitch = (yaw + mx * 0.12) % 360.0, max(-38.0, min(32.0, pitch - my * 0.12))
        keys = pygame.key.get_pressed()
        k = max(0.0, min(1.0, k + (keys[pygame.K_r] - keys[pygame.K_q]) * dt * 0.12))
        a = math.radians(yaw)
        fwd, side = keys[pygame.K_w] - keys[pygame.K_s], keys[pygame.K_d] - keys[pygame.K_a]
        wx, wz = math.sin(a) * fwd + math.cos(a) * side, math.cos(a) * fwd - math.sin(a) * side
        n, run = math.hypot(wx, wz), bool(keys[pygame.K_LSHIFT])
        speed = (5.3 if run else 3.3) if n else 0.0
        want = (wx / n * speed, wz / n * speed) if n else (0.0, 0.0)
        e = min(1.0, dt * 10.0)
        vel = tuple(v + (g - v) * e for v, g in zip(vel, want))
        if climb is not None:
            u, way = climb
            u += way * dt / CLIMB_S
            pose, (x, y, z), body, _rung = S3.ladder_climb(hum, u)
            climb = (u, way) if 0.0 < u < 1.0 else None
            if climb is None:
                y = S.CATWALK_Y if way > 0 else 0.0
                z = S.CATWALK_Z if way > 0 else S.LADDER_Z - 0.7
        else:
            x, y, z = world.move(x, y, z, vel[0] * dt, vel[1] * dt)
            body = w.yaw_mix(body, yaw, min(1.0, dt * 10.0))
            anim.update(dt, vel_xz=vel, yaw_deg=body, aiming=False, sprint=run and speed > 0, crouch=False,
                        floor_fn=lambda fx, fz: world.floor(fx, fz, y), pos=(x, y, z))
            pose = anim.compose(POSES["ready"], POSES["aim"], pitch_deg=pitch, time_s=t, breath_amp=0.35)
        p = math.radians(pitch)
        f = (math.sin(a) * math.cos(p), math.sin(p), math.cos(a) * math.cos(p))
        o = (x, y + 1.73, z)
        rt = (math.cos(a), 0.0, -math.sin(a))
        up = y > S.CATWALK_Y - 1.0
        if up and rt[2] > 0.0:                                  # the signs stand on the north side: look past the other shoulder
            rt = tuple(-c for c in rt)
        out = max(0.0, min(0.85, world.clear(o, rt, 1.15) - 0.3))
        sh = (o[0] + rt[0] * out, o[1], o[2] + rt[2] * out)
        back = max(0.45, min(3.1, world.clear(sh, (-f[0], -f[1], -f[2]), 3.45) - 0.35))
        eye = (sh[0] - f[0] * back, max(y + 0.35, sh[1] - f[1] * back), sh[2] - f[2] * back)
        if up:
            eye = (eye[0], eye[1], min(eye[2], S.CATWALK_Z + 0.45))
        r = S.frame(eye, tuple(c + d * 10.0 for c, d in zip(eye, f)), 62.0, k=k, floods=floods, signs=signs, t=int(t * 1000))
        _cast(r, (x, y, z), body, vasile, int(t * 1000), pose)
        S.present(r, screen)
        lines = [f"WASD walk  Shift run  Q/R time {k:.2f}  F floodlights  T signs  V Vasile  P picture  Esc quit  {clock.get_fps():.0f} fps"]
        if near and climb is None:
            lines.append("E - climb down" if y > 1.0 else "E - climb")
        for i, line in enumerate(lines):
            at = (12, 672) if i == 0 else (500 - font.size(line)[0] // 2, 600)
            screen.blit(font.render(line, True, (12, 12, 14)), (at[0] + 1, at[1] + 1))
            screen.blit(font.render(line, True, (232, 226, 206)), at)
        pygame.display.flip()


def main():
    pygame.init()
    from core.config import HEIGHT, WIDTH
    screen = pygame.display.set_mode((WIDTH, HEIGHT), 0 if SHOTS else pygame.SCALED | pygame.RESIZABLE)
    pygame.display.set_caption("Route 12")
    if SHOTS:
        shots(screen)
    else:
        screen.fill((14, 16, 22))
        screen.blit(pygame.font.SysFont("consolas", 20).render("Building Route 12...", True, (200, 196, 180)), (30, 30))
        pygame.display.flip()
        walk(screen)
    pygame.quit()


if __name__ == "__main__":
    main()
