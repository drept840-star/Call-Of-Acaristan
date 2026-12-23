"""Mobile performance benchmark harness across 2D, 2.5D, and 3D render paths.

Exercises the Android/mobile performance stack (lean GLES mobile shaders,
2-attachment MRT, small-buffer async PBO readback, half-res 2D LightMap,
throttled peripheral ridge scope, GPU sniper desat, and reduced oil-rig ocean)
and prints per-scene median / p95 frame time, readback bytes, CPU sprite count,
and non-black pixel verification.

Usage:
    python tools/mobile_perf_bench.py              # default mobile profile
    python tools/mobile_perf_bench.py --desktop    # desktop baseline
    python tools/mobile_perf_bench.py --quick      # shorter frame count
"""
from __future__ import annotations

import argparse
import os
import statistics
import sys
import time
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = Path(__file__).resolve().parents[1]
SRC = str(ROOT / "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)


def _configure_env(desktop: bool) -> None:
    if desktop:
        os.environ["ACA_MOBILE_3D_FAST"] = "0"
        os.environ["ACA_FAST_2D"] = "0"
        os.environ["ACA_FAST_LIGHT"] = "0"
        os.environ["ACA_MOBILE_PBO"] = "0"
        os.environ["ACA_PLATFORM"] = "pc"
    else:
        os.environ["ACA_MOBILE_3D_FAST"] = "1"
        os.environ["ACA_FAST_2D"] = "1"
        os.environ["ACA_FAST_LIGHT"] = "1"
        os.environ["ACA_MOBILE_PBO"] = "1"
        os.environ["ACA_PLATFORM"] = "mobile"


def _time_loop(fn, warmup: int, frames: int) -> tuple[float, float, float]:
    for i in range(warmup):
        fn(i)
    samples = []
    for i in range(frames):
        t0 = time.perf_counter()
        fn(warmup + i)
        samples.append((time.perf_counter() - t0) * 1000.0)
    samples.sort()
    med = statistics.median(samples)
    p95 = samples[min(len(samples) - 1, int(len(samples) * 0.95))]
    mx = samples[-1]
    return med, p95, mx


def _non_black(surf) -> bool:
    w, h = surf.get_size()
    for fx, fy in ((0.5, 0.5), (0.35, 0.45), (0.65, 0.55), (0.5, 0.25)):
        c = surf.get_at((int(w * fx), int(h * fy)))[:3]
        if (c[0] + c[1] + c[2]) > 15:
            return True
    return False


def _bench_lightmap(frames: int) -> dict:
    import pygame
    from engine.lighting.lightmap import LightMap, falloff_sprite

    surf = pygame.Surface((1000, 700)).convert()
    lm = LightMap()
    lamps = [
        (falloff_sprite(160, (255, 196, 120)), (90 + (i % 4) * 230, 120 + (i // 4) * 320))
        for i in range(8)
    ]

    def step(_i):
        surf.fill((110, 120, 130))
        lm.apply(surf, (46, 52, 68), lamps)

    med, p95, mx = _time_loop(step, 3, frames)
    return {
        "name": "2d_lightmap_8lamps",
        "med_ms": med,
        "p95_ms": p95,
        "max_ms": mx,
        "rb_kb": 0,
        "cpu_sp": 0,
        "ok": _non_black(surf),
    }


def _bench_gl_world(frames: int, *, tier: int = 0, label: str = "gl_world_t0") -> dict:
    import pygame
    from cutscenes.cast3d import humanoid3d
    from engine3d import Light, Mesh, Renderer, box
    from game import perf_governor as _pg

    r = Renderer(640, 448)
    r.light = Light((0.4, 0.8, 0.4), ambient=0.42, diffuse=0.62)
    m = Mesh()
    m.add(box(20.0, 0.2, 20.0, (70, 76, 84), center=(0, -0.1, 0)))
    for bx in (-4.0, -1.5, 1.5, 4.0):
        m.add(box(1.4, 2.2, 1.4, (130, 90, 72), center=(bx, 1.1, 2.5)))
    r.bake(m)
    hum = humanoid3d("biribel")
    lights = [
        {"pos": (bx, 2.8, 1.0), "color": (255, 195, 120), "intensity": 1.1, "range": 9.0}
        for bx in (-4.0, -1.5, 1.5, 4.0)
    ]
    pools = [
        {"pos": (bx, 0.1, 1.0), "color": (255, 195, 120), "intensity": 1.2, "range": 4.5}
        for bx in (-4.0, -1.5, 1.5, 4.0)
    ]
    prev_tier = _pg.governor().tier
    _pg.governor().tier = tier
    _pg.apply(r, resize=True)
    dst = pygame.Surface((1000, 700))

    def step(i):
        ang = i * 0.04
        r.set_camera((0.0, 2.5, -6.0), (0.0, 1.0, 0.5), fov=54)
        r.set_sky({"top": (12, 18, 32), "bot": (44, 58, 84)})
        r.set_lights(lights)
        r.set_pools(pools)
        r.begin()
        r.add_static()
        for ax in (-1.2, 0.0, 1.2):
            r.add_humanoid(hum, {}, (ax, 0.0, -0.5), ang * 15.0)
        if hasattr(r, "flush_to"):
            r.flush_to(dst, post={"bloom": 0.3, "desat": 0.15})
        else:
            r.flush(dst)

    try:
        med, p95, mx = _time_loop(step, 4, frames)
        st = getattr(r, "stats", {})
        rb = int(st.get("readback_bytes", r.w * r.h * 4)) // 1024
        return {
            "name": f"{label} ({r.w}x{r.h})",
            "med_ms": med,
            "p95_ms": p95,
            "max_ms": mx,
            "rb_kb": rb,
            "cpu_sp": int(st.get("cpu_sprites", 0)),
            "ok": _non_black(dst),
        }
    finally:
        _pg.governor().tier = prev_tier
        if hasattr(r, "release"):
            r.release()


def _bench_sniper3d(frames: int) -> dict:
    import pygame
    from missions.m2.sniper3d import SniperCinematic

    cin = SniperCinematic()
    # Jump straight into the dead_air desaturation beat to test GPU desat path.
    cin.t = cin.T["K1"] + 1.2
    dst = pygame.Surface((1000, 700))

    def step(_i):
        cin.t += 1.0 / 60.0
        cin.draw(dst)

    try:
        med, p95, mx = _time_loop(step, 3, frames)
        st = getattr(cin.r, "stats", {})
        rb = int(st.get("readback_bytes", cin.r.w * cin.r.h * 4)) // 1024
        return {
            "name": f"m2_sniper3d ({cin.r.w}x{cin.r.h})",
            "med_ms": med,
            "p95_ms": p95,
            "max_ms": mx,
            "rb_kb": rb,
            "cpu_sp": int(st.get("cpu_sprites", 0)),
            "ok": _non_black(dst),
        }
    finally:
        if hasattr(cin.r, "release"):
            cin.r.release()


def _bench_oil_rig(frames: int) -> dict:
    import pygame
    from cutscenes.oil_rig_3d import OilRigCutscene

    cut = OilRigCutscene(640, 448)
    cut.i = 5  # strike_left (2 rigs burning + attack craft + ocean)
    cut.t = 5000.0
    dst = pygame.Surface((1000, 700))

    def step(i):
        cut.render(dst, 5000 + i * 16)

    try:
        med, p95, mx = _time_loop(step, 3, frames)
        st = getattr(cut.r, "stats", {})
        rb = int(st.get("readback_bytes", cut.r.w * cut.r.h * 4)) // 1024
        return {
            "name": f"oil_rig_3d ({cut.r.w}x{cut.r.h})",
            "med_ms": med,
            "p95_ms": p95,
            "max_ms": mx,
            "rb_kb": rb,
            "cpu_sp": int(st.get("cpu_sprites", 0)),
            "ok": _non_black(dst),
        }
    finally:
        if hasattr(cut.r, "release"):
            cut.r.release()


def _bench_mp_arena_bg(frames: int) -> dict:
    import pygame
    from ui import mp_arena_bg3d

    dst = pygame.Surface((1000, 700))

    def step(_i):
        mp_arena_bg3d.draw_backdrop(dst, "yard")

    med, p95, mx = _time_loop(step, 3, frames)
    r = mp_arena_bg3d._FLY.r
    st = getattr(r, "stats", {}) if r is not None else {}
    rw = getattr(r, "w", 0)
    rh = getattr(r, "h", 0)
    rb = int(st.get("readback_bytes", rw * rh * 4)) // 1024
    return {
        "name": f"mp_arena_bg3d ({rw}x{rh})",
        "med_ms": med,
        "p95_ms": p95,
        "max_ms": mx,
        "rb_kb": rb,
        "cpu_sp": int(st.get("cpu_sprites", 0)),
        "ok": _non_black(dst),
    }


def _bench_m7_raid(frames: int) -> dict:
    import pygame
    from missions.m7 import raid3d as m7r

    m7r.begin()
    dst = pygame.Surface((1000, 700))

    def step(_i):
        m7r.update()
        m7r.draw(dst)

    med, p95, mx = _time_loop(step, 3, frames)
    r = getattr(m7r.F, "_CACHE", {}).get("r")
    st = getattr(r, "stats", {}) if r is not None else {}
    rw = getattr(r, "w", 0)
    rh = getattr(r, "h", 0)
    rb = int(st.get("readback_bytes", rw * rh * 4)) // 1024
    return {
        "name": f"m7_raid3d ({rw}x{rh})",
        "med_ms": med,
        "p95_ms": p95,
        "max_ms": mx,
        "rb_kb": rb,
        "cpu_sp": int(st.get("cpu_sprites", 0)),
        "ok": _non_black(dst),
    }


def _bench_m8_chase(frames: int) -> dict:
    import pygame
    from missions.m8.revenge import chase3d as m8c
    from missions.m8.revenge import chase_set as CS

    m8c.begin()
    dst = pygame.Surface((1000, 700))

    def step(_i):
        m8c.update()
        m8c.draw(dst)

    med, p95, mx = _time_loop(step, 3, frames)
    r = CS.renderer()[0]
    st = getattr(r, "stats", {}) if r is not None else {}
    rw, rh = getattr(r, "w", 0), getattr(r, "h", 0)
    rb = int(st.get("readback_bytes", rw * rh * 4)) // 1024
    return {
        "name": f"m8_chase3d ({rw}x{rh})",
        "med_ms": med,
        "p95_ms": p95,
        "max_ms": mx,
        "rb_kb": rb,
        "cpu_sp": int(st.get("cpu_sprites", 0)),
        "ok": _non_black(dst),
    }


def _bench_m8_flight(frames: int) -> dict:
    import pygame
    from missions.m8.duty import flight3d as m8f
    from missions.m8.duty import flight_set as FS

    m8f.begin()
    dst = pygame.Surface((1000, 700))

    def step(_i):
        m8f.update()
        m8f.draw(dst)

    med, p95, mx = _time_loop(step, 3, frames)
    r = FS.renderer()[0]
    st = getattr(r, "stats", {}) if r is not None else {}
    rw, rh = getattr(r, "w", 0), getattr(r, "h", 0)
    rb = int(st.get("readback_bytes", rw * rh * 4)) // 1024
    return {
        "name": f"m8_flight3d ({rw}x{rh})",
        "med_ms": med,
        "p95_ms": p95,
        "max_ms": mx,
        "rb_kb": rb,
        "cpu_sp": int(st.get("cpu_sprites", 0)),
        "ok": _non_black(dst),
    }


def _bench_m8_ridge(frames: int) -> dict:
    import pygame
    from missions.m8.duty import ridge3d

    st_obj = ridge3d.scene()
    st_obj.begin()
    st_obj.t = 2.0  # past optic ease intro
    dst = pygame.Surface((1000, 700))

    def step(i):
        st_obj.t += 1.0 / 60.0
        st_obj.yaw += 0.08 if (i % 2 == 0) else -0.08
        st_obj.draw(dst)

    med, p95, mx = _time_loop(step, 3, frames)
    r = ridge3d.DS.ridge_renderer(ridge3d.PAD, ridge3d.EYE)
    st = getattr(r, "stats", {}) if r is not None else {}
    rw = getattr(r, "w", 0)
    rh = getattr(r, "h", 0)
    rb = int(st.get("readback_bytes", rw * rh * 4)) // 1024
    return {
        "name": f"m8_ridge3d ({rw}x{rh})",
        "med_ms": med,
        "p95_ms": p95,
        "max_ms": mx,
        "rb_kb": rb,
        "cpu_sp": int(st.get("cpu_sprites", 0)),
        "ok": _non_black(dst),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Mobile 45+ FPS benchmark harness")
    ap.add_argument("--desktop", action="store_true", help="Run desktop baseline instead of mobile")
    ap.add_argument("--quick", action="store_true", help="Fewer timed frames per scene")
    args = ap.parse_args()

    _configure_env(args.desktop)
    import pygame

    pygame.init()
    pygame.display.set_mode((1000, 700))

    frames = 10 if args.quick else 24
    mode_lbl = "DESKTOP" if args.desktop else "MOBILE-FAST"
    print(f"=== MOBILE PERF BENCH ({mode_lbl}, {frames} frames/scene) ===")
    print(f"{'SCENE':<30} {'MED ms':>8} {'P95 ms':>8} {'MAX ms':>8} {'RB KB':>7} {'CPUsp':>6} {'OK':>4}")
    print("-" * 78)

    benches = [
        lambda: _bench_lightmap(frames),
        lambda: _bench_gl_world(frames, tier=0, label="gl_world_t0"),
        lambda: _bench_gl_world(frames, tier=4, label="gl_world_t4"),
        lambda: _bench_oil_rig(frames),
        lambda: _bench_sniper3d(frames),
        lambda: _bench_mp_arena_bg(frames),
        lambda: _bench_m7_raid(frames),
        lambda: _bench_m8_chase(frames),
        lambda: _bench_m8_flight(frames),
        lambda: _bench_m8_ridge(frames),
    ]

    all_ok = True
    for fn in benches:
        res = fn()
        ok_s = "OK" if res["ok"] else "FAIL"
        all_ok = all_ok and res["ok"]
        print(
            f"{res['name']:<30} {res['med_ms']:8.2f} {res['p95_ms']:8.2f} "
            f"{res['max_ms']:8.2f} {res['rb_kb']:7d} {res['cpu_sp']:6d} {ok_s:>4}"
        )

    print("-" * 78)
    print("BENCH STATUS:", "OK" if all_ok else "FAILED")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
