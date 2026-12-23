"""Deterministic headless clip capturer for tools/shorts_pack/.

Each clip runs in an isolated subprocess when invoked via ``--all`` or a list
of names so env vars (``ACA_PLATFORM=mobile``, ``ACARISTAN_RENDERER=software``)
and the legacy July 2026 git worktree never collide.

Usage:
    python tools/shorts_pack/capture_clips.py --all
    python tools/shorts_pack/capture_clips.py m7_pig menu_phone m7_choice
    python tools/shorts_pack/capture_clips.py --clip m6_train_sw   # worker mode
"""
from __future__ import annotations

import argparse
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_RAW = ROOT / "outputs" / "shorts_pack" / "raw"
JUL_COMMIT = "310c385"
SCRATCH_WORKTREE = Path(
    os.environ.get(
        "ACA_JUL_WORKTREE",
        str(Path(tempfile.gettempdir()) / "aca_jul20_worktree"),
    )
)
FPS = 30

ALL_CLIPS = [
    "jul20",
    "m1_25d",
    "m2_sniper",
    "m3_os",
    "m6_train",
    "m6_train_sw",
    "m7_pig",
    "m7_goat",
    "m7_minigame",
    "m7_raid",
    "m7_choice",
    "m8_chase",
    "m8_mansion",
    "menu_phone",
    "mobile_m1",
    "mobile_m6",
]


def _ffmpeg() -> str:
    for cand in (os.environ.get("FFMPEG"), shutil.which("ffmpeg")):
        if cand and os.path.exists(cand):
            return cand
    raise RuntimeError("ffmpeg not found on PATH")


def _open_encoder(out_mp4: Path, w: int, h: int, fps: int = FPS) -> subprocess.Popen:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    return subprocess.Popen(
        [
            _ffmpeg(), "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
            "-c:v", "libx264", "-preset", "fast", "-crf", "17",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            str(out_mp4),
        ],
        stdin=subprocess.PIPE,
    )


def _close_encoder(proc: subprocess.Popen, out_mp4: Path) -> None:
    if proc.stdin is not None:
        proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg exited {rc} for {out_mp4}")


def _write_surf(proc: subprocess.Popen, surf) -> None:
    import pygame
    assert proc.stdin is not None
    w, h = surf.get_size()
    if w % 2 or h % 2:
        surf = surf.subsurface((0, 0, w - (w % 2), h - (h % 2)))
    proc.stdin.write(pygame.image.tobytes(surf, "RGB"))


def _fake_keys(pressed=()):
    import pygame

    class _K:
        def __init__(self, active):
            self._a = set(active)

        def __getitem__(self, k):
            return k in self._a

        def __len__(self):
            return 512

    return _K(pressed)


def _bootstrap_src(*, renderer: str | None = None, platform: str | None = None, td_2d: bool = False):
    os.chdir(ROOT)
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["SDL_AUDIODRIVER"] = "dummy"
    os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
    os.environ["ACA_FREEZE"] = "1"
    if renderer:
        os.environ["ACARISTAN_RENDERER"] = renderer
    if platform:
        os.environ["ACA_PLATFORM"] = platform
    else:
        os.environ.pop("ACA_PLATFORM", None)
    if td_2d:
        os.environ["ACA_TD_2D"] = "1"
    else:
        os.environ.pop("ACA_TD_2D", None)
    if str(ROOT / "src") not in sys.path:
        sys.path.insert(0, str(ROOT / "src"))

    # Sandbox saves/settings so we never mutate player files
    tmp = Path(tempfile.mkdtemp(prefix="aca_short_cap_"))
    from core import save_system as _sv
    from core import settings_store as _st
    _sv.SAVE_FILE = str(tmp / "save_data.json")
    _st.SAVE_FILE = str(tmp / "settings.json")

    import pygame
    pygame.init()
    from core import config
    from core.user_settings import SETTINGS
    SETTINGS.quality_3d = 2
    return pygame, config


# ---------------------------------------------------------------------------
# Individual clip capturers
# ---------------------------------------------------------------------------
def cap_m7_pig(out_mp4: Path) -> None:
    """Studio turntable of Bodi's real 3D pig walking via m7pig3d."""
    pygame, _cfg = _bootstrap_src(renderer="gl")
    import engine3d
    from engine3d import Light, Mesh, box, quad_xz, rot_y
    from cutscenes import m7pig3d

    rw, rh = 720, 720
    r = engine3d.Renderer(rw, rh, fog=(226, 206, 174), fog_start=6.5, fog_end=22.0)
    r.light = Light(direction=(-0.55, 0.78, -0.45), ambient=0.58, diffuse=0.72, sky=0.22, tint=(1.0, 0.96, 0.88))

    # Warm sunlit farmyard ground + rustic fence backdrop
    ground = Mesh()
    ground.add(quad_xz(-12, -12, 12, 12, 0.0, (116, 102, 74), seg=12,
                       colfn=lambda x, z: (118, 108, 76) if (int(x * 2) + int(z * 2)) % 2 == 0 else (106, 94, 68)))
    for i in range(-5, 6):
        ground.add(box(0.11, 0.85, 0.11, (96, 72, 48), center=(i * 1.15, 0.425, 2.35)))
    ground.add(box(12.2, 0.10, 0.07, (112, 84, 54), center=(0.0, 0.68, 2.32)))
    ground.add(box(12.2, 0.10, 0.07, (108, 80, 52), center=(0.0, 0.34, 2.32)))
    # Little wooden trough + golden hay bales for charm
    ground.add(box(0.95, 0.24, 0.38, (98, 72, 46), center=(-1.15, 0.12, 0.75)))
    ground.add(box(0.84, 0.04, 0.28, (76, 124, 148), center=(-1.15, 0.24, 0.75)))
    ground.add(box(0.75, 0.52, 0.55, (198, 168, 88), center=(1.35, 0.26, 1.30)))
    ground.add(box(0.70, 0.48, 0.50, (188, 158, 82), center=(1.82, 0.24, 0.85)))
    r.bake(ground)

    poses = [m7pig3d.pig_pose(i) for i in range(m7pig3d.FRAMES)]
    faces_by_i = [[(f[0], f[1], f[2], f[3], None, f[4]) for f in p.faces] for p in poses]
    surf = pygame.Surface((rw, rh))

    # Build a warm golden-hour sky gradient background
    sky = pygame.Surface((rw, rh))
    for y in range(rh):
        k = y / float(rh)
        if k < 0.55:
            t = k / 0.55
            col = (int(118 + 114 * t), int(162 + 52 * t), int(214 - 46 * t))
        else:
            t = (k - 0.55) / 0.45
            col = (int(232 - 36 * t), int(214 - 48 * t), int(168 - 52 * t))
        pygame.draw.line(sky, col, (0, y), (rw, y))

    dur_s = 6.0
    n_frames = int(dur_s * FPS)
    proc = _open_encoder(out_mp4, rw, rh)
    for idx in range(n_frames):
        t = idx / float(FPS)
        angle = 22.0 + t * 62.0
        dist = 2.05 - 0.28 * math.sin(min(1.0, t / 4.5) * math.pi * 0.5)
        eye = (math.sin(math.radians(angle)) * dist, 0.92 + 0.14 * math.sin(t * 1.1),
               -math.cos(math.radians(angle)) * dist)
        r.set_camera(eye, (0.04, 0.36, 0.0), 40.0)
        if hasattr(r, "set_sun_shadow"):
            r.set_sun_shadow((0.55, -0.78, 0.45), (0.0, 0.0, 0.0), 3.6, k=0.45)
        r.begin()
        r.add_static()
        r.add_blob_shadow((0.0, 0.0, 0.0), 0.52, 0.28, strength=0.38)
        pf = int((t * 1.55) * m7pig3d.FRAMES) % m7pig3d.FRAMES
        pm = poses[pf]
        bob_y = 0.0
        yaw_m = rot_y(180.0 + 14.0 * math.sin(t * 0.7))
        from engine3d.core import m_apply
        wv = [m_apply(yaw_m, v) for v in pm.verts]
        r.add_dynamic([(v[0], v[1] + bob_y, v[2]) for v in wv], faces_by_i[pf])
        surf.blit(sky, (0, 0))
        r.flush(surf, bg=None)
        _write_surf(proc, surf)
    _close_encoder(proc, out_mp4)
    print(f"[m7_pig] {n_frames} frames -> {out_mp4}")


def cap_menu_phone(out_mp4: Path) -> None:
    """Live 3D safehouse menu dialing 2019 (Balaceanu), 4471 (Relay 07), and 0666 (glitch!)."""
    pygame, cfg = _bootstrap_src(renderer="gl")
    from engine.core import pin_wall, unpin_wall
    from ui import menu3d, menu_egg

    menu3d.reset_camera("idle")
    menu_egg.reset_session(clear_lamp=True)
    # Force-set Biribel's outfit & lamp state clean
    menu3d.set_station("idle")
    menu3d.set_props_state(lamp_on=True, crt_mode="", biribel_expr="stern", phone_ringing=True)

    W, H = cfg.WIDTH, cfg.HEIGHT
    surf = pygame.Surface((W, H))

    # Timeline in seconds (total 15.0 s — plenty of room for clean cuts/edits in Short #5)
    # 0.0..1.2   : idle safehouse, phone ringing (INCOMING CALL [P])
    # 1.2        : open_phone(False) -> zoom smoothly to phone station
    # 1.5..2.8   : dial 2-0-1-9
    # 2.85       : submit 2019 (Balaceanu screams, Biribel grins!)
    # 2.85..6.8  : hold call 2019
    # 6.85       : back to dialpad (RETURN)
    # 7.1..8.2   : dial 4-4-7-1
    # 8.25       : submit 4471 (Relay 07 CRT flips!)
    # 8.25..10.8 : hold call 4471
    # 10.85      : back to dialpad
    # 11.0..12.1 : dial 0-6-6-6
    # 12.15      : submit 0666 (CORRUPTED CRT + "WRONG VAULT, OPERATOR")
    # 12.15..15.0: hold glitching call
    events = {
        36: ("open", ""),
        46: ("key", "2"), 56: ("key", "0"), 66: ("key", "1"), 76: ("key", "9"),
        86: ("enter", ""),
        205: ("enter", ""),
        214: ("key", "4"), 224: ("key", "4"), 234: ("key", "7"), 244: ("key", "1"),
        254: ("enter", ""),
        325: ("enter", ""),
        332: ("key", "0"), 341: ("key", "6"), 350: ("key", "6"), 359: ("key", "6"),
        368: ("enter", ""),
    }

    n_frames = 450
    proc = _open_encoder(out_mp4, W, H)
    t_ms = 1000
    for idx in range(n_frames):
        pin_wall(t_ms)
        ev = events.get(idx)
        if ev is not None:
            kind, ch = ev
            if kind == "open":
                menu_egg.open_phone(answer_if_ringing=False)
            elif kind == "key":
                e = pygame.event.Event(pygame.KEYDOWN, key=getattr(pygame, f"K_{ch}"), unicode=ch)
                menu_egg.handle_keydown(e)
            elif kind == "enter":
                e = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, unicode="\r")
                menu_egg.handle_keydown(e)
        menu_egg.update(1.0 / FPS)
        surf.fill((8, 10, 14))
        menu3d.render_into(surf)
        menu_egg.draw_overlay(surf)
        _write_surf(proc, surf)
        t_ms += int(round(1000.0 / FPS))
    unpin_wall()
    _close_encoder(proc, out_mp4)
    print(f"[menu_phone] {n_frames} frames -> {out_mp4}")


def cap_m7_choice(out_mp4: Path) -> None:
    """Spoiler-free KR-7 radio tuner toggling Ch 1 <-> Ch 2 (never transmits!)."""
    pygame, cfg = _bootstrap_src(renderer="gl")
    from engine.core import pin_wall, unpin_wall
    from missions.m7 import choice

    t_ms = 5000
    pin_wall(t_ms)
    choice.begin(lambda: None)

    W, H = cfg.WIDTH, cfg.HEIGHT
    surf = pygame.Surface((W, H))
    n_frames = 180  # 6.0 s
    proc = _open_encoder(out_mp4, W, H)
    for idx in range(n_frames):
        pin_wall(t_ms)
        if idx == 35:
            choice._select(0)
        elif idx == 85:
            choice._select(1)
        elif idx == 135:
            choice._select(0)
        choice.update(_fake_keys())
        surf.fill((0, 0, 0))
        choice.draw(surf)
        _write_surf(proc, surf)
        t_ms += int(round(1000.0 / FPS))
    unpin_wall()
    _close_encoder(proc, out_mp4)
    print(f"[m7_choice] {n_frames} frames -> {out_mp4}")


def cap_m7_minigame(out_mp4: Path) -> None:
    """Live animated M7 Tractor pull-start/speed minigame."""
    pygame, cfg = _bootstrap_src(renderer="gl")
    from engine.core import pin_wall, unpin_wall
    from missions.m7 import maps as M, minigames

    t_ms = 1000
    pin_wall(t_ms)
    W, H = cfg.WIDTH, cfg.HEIGHT
    surf = pygame.Surface((W, H))
    puzzle = minigames.TractorPuzzle(M.tractor_route_px(), t_ms)

    n_frames = 150  # 5.0 s
    proc = _open_encoder(out_mp4, W, H)
    for idx in range(n_frames):
        pin_wall(t_ms)
        ctrl = puzzle.route[puzzle.i][6] if puzzle.i < len(puzzle.route) else "w"
        if hasattr(puzzle, "held"):
            puzzle.held = {ctrl} if (idx % 45 < 34) else set()
        if hasattr(puzzle, "state") and idx == 12:
            puzzle.state = "drive"
        if hasattr(puzzle, "speed"):
            puzzle.speed = min(1.0, max(0.08, 0.55 + 0.38 * math.sin(idx * 0.11)))
        if hasattr(puzzle, "progress"):
            puzzle.progress = min(0.95, (idx % 90) / 90.0)
        try:
            puzzle.update(t_ms)
        except Exception:
            pass
        # Rich rustic farm background behind the minigame card
        surf.fill((28, 23, 17))
        for y in range(0, H, 16):
            pygame.draw.line(surf, (38, 31, 22), (0, y), (W, y), 2)
        minigames.draw_tractor(surf, puzzle, t_ms)
        _write_surf(proc, surf)
        t_ms += int(round(1000.0 / FPS))
    unpin_wall()
    _close_encoder(proc, out_mp4)
    print(f"[m7_minigame] {n_frames} frames -> {out_mp4}")


def cap_m3_os(out_mp4: Path) -> None:
    """Live M3 Upload OS retro desktop booting + opening browser."""
    pygame, cfg = _bootstrap_src(renderer="gl")
    from engine.core import pin_wall, unpin_wall
    from ui import upload_os

    t_ms = 1000
    pin_wall(t_ms)
    W, H = cfg.WIDTH, cfg.HEIGHT
    surf = pygame.Surface((W, H))
    upload_os.start_upload_os()

    n_frames = 180  # 6.0 s
    proc = _open_encoder(out_mp4, W, H)
    for idx in range(n_frames):
        pin_wall(t_ms)
        if idx == 38:
            upload_os._os_phase = "login"
        elif idx == 72:
            upload_os._os_phase = "desktop"
        elif idx == 112:
            upload_os._os_phase = "browser"
            if hasattr(upload_os, "_browser_page"):
                upload_os._browser_page = "upload"
        elif idx == 146:
            upload_os._os_phase = "upload"
        mx = int(420 + 180 * math.sin(idx * 0.09))
        my = int(340 + 90 * math.cos(idx * 0.07))
        upload_os.update_upload_os(_fake_keys(), (mx, my))
        surf.fill((12, 18, 28))
        upload_os.draw_upload_os(surf)
        _write_surf(proc, surf)
        t_ms += int(round(1000.0 / FPS))
    unpin_wall()
    _close_encoder(proc, out_mp4)
    print(f"[m3_os] {n_frames} frames -> {out_mp4}")


def cap_m1_25d(out_mp4: Path, *, mobile: bool = False) -> None:
    """Fresh live M1 2.5D warehouse stealth/action (PC or mobile preview)."""
    platform = "mobile" if mobile else None
    pygame, cfg = _bootstrap_src(renderer="gl", platform=platform)
    from engine.core import pin_wall, unpin_wall
    from core import game_core as gc
    from core.state import STATE
    from missions.m1 import draw as m1_draw, update as m1_upd

    t_ms = 2000
    pin_wall(t_ms)
    if mobile:
        from mobile import platform as mp, touch_overlay
        mp.apply_mobile_strings()
        W, H = 1516, 700
        ov = touch_overlay.overlay()
        ov.set_state("GAME", combat_ctx={"is_3d": False, "has_molotov": True, "has_brick": True, "can_swap_wep": True})
    else:
        W, H = cfg.WIDTH, cfg.HEIGHT
        ov = None
    # Keep display surface at logical 1000x700 so m1_draw paints cleanly into cfg.screen
    pygame.display.set_mode((cfg.WIDTH, cfg.HEIGHT))
    gc.start_mission()
    STATE.active_mission = "MISSION1"
    # Skip initial intro radio wait so action starts fast
    STATE.dialogue_active = False
    out_surf = pygame.Surface((W, H))

    n_frames = 180  # 6.0 s
    proc = _open_encoder(out_mp4, W, H)
    for idx in range(n_frames):
        pin_wall(t_ms)
        # Walk right & slightly down toward the warehouse firefight, shoot in bursts
        held = [pygame.K_d]
        if 30 <= idx < 95:
            held.append(pygame.K_s)
        if 95 <= idx < 150:
            held.append(pygame.K_w)
        keys = _fake_keys(held)
        aim_x = int(580 + 180 * math.sin(idx * 0.08))
        aim_y = int(350 + 90 * math.cos(idx * 0.06))
        pygame.mouse.get_pos = lambda ax=aim_x, ay=aim_y: (ax, ay)
        firing = (idx % 24 in (8, 9, 10, 14, 15))
        pygame.mouse.get_pressed = lambda f=firing: (f, False, False)
        for _ in range(2):
            m1_upd.game_update(keys)
            t_ms += 16
            pin_wall(t_ms)
        cx, cy = int(STATE.camera_x), int(STATE.camera_y)
        cfg.screen.fill((10, 12, 16))
        m1_draw.game_draw(cx, cy)
        if mobile and ov is not None:
            # Draw aspect-matched black rails + 1000x700 canvas + authentic touch controls
            out_surf.fill((8, 10, 14))
            ox = (W - cfg.WIDTH) // 2
            out_surf.blit(cfg.screen, (ox, 0))
            ov.draw(out_surf)
            _write_surf(proc, out_surf)
        else:
            _write_surf(proc, cfg.screen)
    unpin_wall()
    _close_encoder(proc, out_mp4)
    print(f"[{'mobile_m1' if mobile else 'm1_25d'}] {n_frames} frames -> {out_mp4}")


def cap_m2_sniper(out_mp4: Path) -> None:
    """Live M2 Route 12 3D dusk sniper ambush."""
    pygame, cfg = _bootstrap_src(renderer="gl")
    from engine.core import pin_wall, unpin_wall
    from missions.m2 import sniper3d

    t_ms = 2000
    pin_wall(t_ms)
    W, H = cfg.WIDTH, cfg.HEIGHT
    pygame.display.set_mode((W, H))
    surf = pygame.Surface((W, H))

    cine = sniper3d.SniperCinematic()
    # Advance past the initial black fade-in so we capture bright dusk convoy action
    for _ in range(90):
        t_ms += 33
        pin_wall(t_ms)
        cine.update()
    dur_s = 6.0
    n_frames = int(dur_s * FPS)
    proc = _open_encoder(out_mp4, W, H)
    for _idx in range(n_frames):
        pin_wall(t_ms)
        cine.update()
        surf.fill((6, 8, 12))
        cine.draw(surf)
        _write_surf(proc, surf)
        t_ms += int(round(1000.0 / FPS))
    unpin_wall()
    _close_encoder(proc, out_mp4)
    print(f"[m2_sniper] {n_frames} frames -> {out_mp4}")


def cap_m6_train(out_mp4: Path, *, renderer: str = "gl", mobile: bool = False) -> None:
    """Live M6 moving border-train 3D shootout (GL, Software, or Mobile Preview)."""
    platform = "mobile" if mobile else None
    pygame, cfg = _bootstrap_src(renderer=renderer, platform=platform)
    from engine.core import pin_wall, unpin_wall
    from missions.m6 import train3d

    t_ms = 2000
    pin_wall(t_ms)
    if mobile:
        from mobile import platform as mp, touch_overlay
        mp.apply_mobile_strings()
        W, H = 1516, 700
        ov = touch_overlay.overlay()
        ov.set_state("GAME", combat_ctx={"is_3d": True, "has_molotov": False, "has_brick": False, "can_swap_wep": True})
    else:
        W, H = cfg.WIDTH, cfg.HEIGHT
        ov = None
    pygame.display.set_mode((W, H))
    canvas = pygame.Surface((cfg.WIDTH, cfg.HEIGHT))
    out_surf = pygame.Surface((W, H))

    train3d.begin(False)
    n_frames = 180 if renderer == "gl" else 90  # software renders 3 s (plenty for split-screen proof)
    proc = _open_encoder(out_mp4, W, H)
    # Force a clean camera sweep & live muzzle flashes so it looks cinematic right away
    for idx in range(n_frames):
        pin_wall(t_ms)
        firing = (idx % 20 in (3, 4, 5, 11, 12))
        keys = _fake_keys([pygame.K_w] if idx < 45 else ([pygame.K_d] if idx < 110 else [pygame.K_a]))
        dx = int(10 * math.sin(idx * 0.09))
        dy = int(2 * math.cos(idx * 0.07))
        pygame.mouse.get_rel = lambda a=dx, b=dy: (a, b)
        pygame.mouse.get_pos = lambda: (cfg.WIDTH // 2, cfg.HEIGHT // 2)
        pygame.mouse.get_pressed = lambda f=firing: (f, idx >= 55 and idx < 120, False)
        for _ in range(2):
            train3d.update(keys, (cfg.WIDTH // 2, cfg.HEIGHT // 2))
            t_ms += 16
            pin_wall(t_ms)
        canvas.fill((0, 0, 0))
        train3d.draw(canvas)
        if mobile and ov is not None:
            out_surf.fill((8, 10, 14))
            ox = (W - cfg.WIDTH) // 2
            out_surf.blit(canvas, (ox, 0))
            ov.draw(out_surf)
            _write_surf(proc, out_surf)
        else:
            _write_surf(proc, canvas)
    unpin_wall()
    _close_encoder(proc, out_mp4)
    print(f"[m6_train_{renderer}{'_mob' if mobile else ''}] {n_frames} frames -> {out_mp4}")


def cap_m7_raid(out_mp4: Path) -> None:
    """Live M7 burning hill-country 3D shotgun firefight."""
    pygame, cfg = _bootstrap_src(renderer="gl")
    from engine.core import pin_wall, unpin_wall
    from missions.m7 import raid3d

    t_ms = 2000
    pin_wall(t_ms)
    W, H = cfg.WIDTH, cfg.HEIGHT
    pygame.display.set_mode((W, H))
    canvas = pygame.Surface((W, H))
    raid3d.begin()

    n_frames = 180
    proc = _open_encoder(out_mp4, W, H)
    for idx in range(n_frames):
        pin_wall(t_ms)
        firing = (idx % 28 in (6, 7, 8, 16, 17))
        dx = int(8 * math.sin(idx * 0.08))
        pygame.mouse.get_rel = lambda a=dx: (a, 0)
        pygame.mouse.get_pos = lambda: (W // 2, H // 2)
        pygame.mouse.get_pressed = lambda f=firing: (f, False, False)
        keys = _fake_keys([pygame.K_w] if idx < 60 else [pygame.K_a])
        for _ in range(2):
            raid3d.update(keys)
            t_ms += 16
            pin_wall(t_ms)
        canvas.fill((0, 0, 0))
        raid3d.draw(canvas)
        _write_surf(proc, canvas)
    unpin_wall()
    _close_encoder(proc, out_mp4)
    print(f"[m7_raid] {n_frames} frames -> {out_mp4}")


def cap_m7_goat(out_mp4: Path) -> None:
    """Live M7 orchard goat rescue chase!"""
    pygame, cfg = _bootstrap_src(renderer="gl")
    from engine.core import pin_wall, unpin_wall
    from missions.m7 import farmyard, goat_rescue

    t_ms = 2000
    pin_wall(t_ms)
    W, H = cfg.WIDTH, cfg.HEIGHT
    pygame.display.set_mode((W, H))
    canvas = pygame.Surface((W, H))

    # Initialize farmyard properly and launch GoatRescue via its own helper
    farmyard.begin("chores", lambda: None)
    farmyard._start_rescue()
    gr = getattr(farmyard, "_RESCUE", None) or farmyard._S.get("rescue")
    n_frames = 180
    proc = _open_encoder(out_mp4, W, H)
    for idx in range(n_frames):
        pin_wall(t_ms)
        held = [pygame.K_d]
        if gr is not None and hasattr(gr, "goat") and hasattr(gr, "bodi"):
            dx = float(gr.goat[0] - gr.bodi[0])
            dy = float(gr.goat[1] - gr.bodi[1])
            held = []
            if dx > 12:
                held.append(pygame.K_d)
            elif dx < -12:
                held.append(pygame.K_a)
            if dy > 12:
                held.append(pygame.K_s)
            elif dy < -12:
                held.append(pygame.K_w)
        if idx % 35 in (5, 6):
            held.append(pygame.K_e)
        keys = _fake_keys(held)
        for _ in range(2):
            farmyard.update(keys)
            t_ms += 16
            pin_wall(t_ms)
        canvas.fill((22, 30, 18))
        farmyard.draw(canvas)
        _write_surf(proc, canvas)
    unpin_wall()
    _close_encoder(proc, out_mp4)
    print(f"[m7_goat] {n_frames} frames -> {out_mp4}")


def cap_m8_chase(out_mp4: Path) -> None:
    """Live M8 Revenge tractor highway chase."""
    pygame, cfg = _bootstrap_src(renderer="gl")
    from engine.core import pin_wall, unpin_wall
    from missions.m8.revenge import chase3d

    t_ms = 2000
    pin_wall(t_ms)
    W, H = cfg.WIDTH, cfg.HEIGHT
    pygame.display.set_mode((W, H))
    canvas = pygame.Surface((W, H))
    chase3d.begin()

    n_frames = 180
    proc = _open_encoder(out_mp4, W, H)
    for idx in range(n_frames):
        pin_wall(t_ms)
        firing = (idx % 18 in (2, 3, 4, 9, 10))
        dx = int(6 * math.sin(idx * 0.07))
        pygame.mouse.get_rel = lambda a=dx: (a, 0)
        pygame.mouse.get_pos = lambda: (W // 2 + int(120 * math.sin(idx * 0.05)), H // 2)
        pygame.mouse.get_pressed = lambda f=firing: (f, False, False)
        keys = _fake_keys()
        for _ in range(2):
            chase3d.update(keys)
            t_ms += 16
            pin_wall(t_ms)
        canvas.fill((0, 0, 0))
        chase3d.draw(canvas)
        _write_surf(proc, canvas)
    unpin_wall()
    _close_encoder(proc, out_mp4)
    print(f"[m8_chase] {n_frames} frames -> {out_mp4}")


def cap_m8_mansion(out_mp4: Path) -> None:
    """Live M8 Duty mansion firefight."""
    pygame, cfg = _bootstrap_src(renderer="gl")
    from engine.core import pin_wall, unpin_wall
    from missions.m8.duty import mansion3d

    t_ms = 2000
    pin_wall(t_ms)
    W, H = cfg.WIDTH, cfg.HEIGHT
    pygame.display.set_mode((W, H))
    canvas = pygame.Surface((W, H))
    mansion3d.begin()

    n_frames = 180
    proc = _open_encoder(out_mp4, W, H)
    for idx in range(n_frames):
        pin_wall(t_ms)
        firing = (idx % 22 in (5, 6, 7, 13))
        dx = int(7 * math.sin(idx * 0.08))
        pygame.mouse.get_rel = lambda a=dx: (a, 0)
        pygame.mouse.get_pos = lambda: (W // 2, H // 2)
        pygame.mouse.get_pressed = lambda f=firing: (f, False, False)
        keys = _fake_keys([pygame.K_w] if idx < 70 else [pygame.K_d])
        for _ in range(2):
            mansion3d.update(keys)
            t_ms += 16
            pin_wall(t_ms)
        canvas.fill((0, 0, 0))
        mansion3d.draw(canvas)
        _write_surf(proc, canvas)
    unpin_wall()
    _close_encoder(proc, out_mp4)
    print(f"[m8_mansion] {n_frames} frames -> {out_mp4}")


def _ensure_jul_worktree() -> Path:
    if (SCRATCH_WORKTREE / "acaristan.py").exists():
        return SCRATCH_WORKTREE
    SCRATCH_WORKTREE.parent.mkdir(parents=True, exist_ok=True)
    if SCRATCH_WORKTREE.exists():
        subprocess.run(["git", "worktree", "remove", "--force", str(SCRATCH_WORKTREE)], cwd=ROOT, check=False)
    subprocess.run(
        ["git", "worktree", "add", "--detach", str(SCRATCH_WORKTREE), JUL_COMMIT],
        cwd=ROOT, check=True,
    )
    return SCRATCH_WORKTREE


def cap_jul20(out_mp4: Path) -> None:
    """Capture REAL July 20, 2026 flat-2D Mission 1 gameplay from commit 310c385."""
    wt = _ensure_jul_worktree()
    driver_code = f"""
import os, sys, math, subprocess, tempfile
os.chdir({str(wt)!r})
os.environ['SDL_VIDEODRIVER'] = 'dummy'
os.environ['SDL_AUDIODRIVER'] = 'dummy'
os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = '1'
sys.path.insert(0, {str(wt)!r})

import pygame
import config
import save_system
tmp = tempfile.mkdtemp(prefix='jul20_save_')
save_system.SAVE_FILE = os.path.join(tmp, 'save_data.json')
import game_core as gc
from state import STATE
import mission

gc.start_mission()
STATE.active_mission = 'MISSION1'
# Skip any initial dialogue delay so gameplay renders live
STATE.dialogue_active = False
if hasattr(STATE, 'mission1_intro_done'):
    STATE.mission1_intro_done = True

class _K:
    def __init__(self, active): self._a = set(active)
    def __getitem__(self, k): return k in self._a
    def __len__(self): return 512

W, H = config.WIDTH, config.HEIGHT
proc = subprocess.Popen([
    {_ffmpeg()!r}, '-y', '-v', 'error',
    '-f', 'rawvideo', '-pix_fmt', 'rgb24',
    '-s', f'{{W}}x{{H}}', '-r', '{FPS}', '-i', '-',
    '-c:v', 'libx264', '-preset', 'fast', '-crf', '17',
    '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
    {str(out_mp4)!r},
], stdin=subprocess.PIPE)

n_frames = 180
for idx in range(n_frames):
    held = [pygame.K_d]
    if 25 <= idx < 95: held.append(pygame.K_s)
    elif 95 <= idx < 150: held.append(pygame.K_w)
    ax = int(580 + 180 * math.sin(idx * 0.09))
    ay = int(340 + 100 * math.cos(idx * 0.07))
    pygame.mouse.get_pos = lambda a=ax, b=ay: (a, b)
    firing = (idx % 20 in (6, 7, 8))
    pygame.mouse.get_pressed = lambda f=firing: (f, False, False)
    keys = _K(held)
    for _ in range(2):
        mission.game_update(keys)
    cx = int(getattr(STATE, 'cam_x', 0))
    cy = int(getattr(STATE, 'cam_y', 0))
    config.screen.fill((0, 0, 0))
    mission.game_draw(cx, cy)
    proc.stdin.write(pygame.image.tobytes(config.screen, 'RGB'))

proc.stdin.close()
rc = proc.wait()
if rc != 0:
    raise SystemExit(rc)
print('[jul20]', n_frames, 'frames ->', {str(out_mp4)!r})
"""
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    res = subprocess.run([sys.executable, "-c", driver_code], cwd=str(wt))
    if res.returncode != 0:
        raise RuntimeError(f"jul20 capture failed with code {res.returncode}")


DISPATCH = {
    "jul20": cap_jul20,
    "m1_25d": lambda p: cap_m1_25d(p, mobile=False),
    "m2_sniper": cap_m2_sniper,
    "m3_os": cap_m3_os,
    "m6_train": lambda p: cap_m6_train(p, renderer="gl", mobile=False),
    "m6_train_sw": lambda p: cap_m6_train(p, renderer="software", mobile=False),
    "m7_pig": cap_m7_pig,
    "m7_goat": cap_m7_goat,
    "m7_minigame": cap_m7_minigame,
    "m7_raid": cap_m7_raid,
    "m7_choice": cap_m7_choice,
    "m8_chase": cap_m8_chase,
    "m8_mansion": cap_m8_mansion,
    "menu_phone": cap_menu_phone,
    "mobile_m1": lambda p: cap_m1_25d(p, mobile=True),
    "mobile_m6": lambda p: cap_m6_train(p, renderer="gl", mobile=True),
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("clips", nargs="*", help="Clip names to capture")
    ap.add_argument("--all", action="store_true", help="Capture all clips")
    ap.add_argument("--clip", help="Internal single-process worker mode")
    ap.add_argument("--force", action="store_true", help="Re-capture even if mp4 exists")
    ap.add_argument("--cleanup-worktree", action="store_true", help="Remove temporary jul20 worktree after capture")
    args = ap.parse_args()

    OUT_RAW.mkdir(parents=True, exist_ok=True)
    if args.clip:
        fn = DISPATCH[args.clip]
        out = OUT_RAW / f"{args.clip}.mp4"
        fn(out)
        return 0

    targets = ALL_CLIPS if args.all else args.clips
    if not targets:
        print("Available clips:", ", ".join(ALL_CLIPS))
        return 0

    failed = []
    for name in targets:
        if name not in DISPATCH:
            print(f"Unknown clip: {name}")
            failed.append(name)
            continue
        out = OUT_RAW / f"{name}.mp4"
        if out.exists() and out.stat().st_size > 10_000 and not args.force:
            print(f"[skip] {name} already exists ({out.stat().st_size // 1024} KB)")
            continue
        print(f"=== capturing {name} ===", flush=True)
        res = subprocess.run([sys.executable, __file__, "--clip", name], cwd=str(ROOT))
        if res.returncode != 0:
            print(f"[FAIL] {name} exited {res.returncode}", flush=True)
            failed.append(name)

    if args.cleanup_worktree and SCRATCH_WORKTREE.exists():
        subprocess.run(["git", "worktree", "remove", "--force", str(SCRATCH_WORKTREE)], cwd=ROOT, check=False)

    if failed:
        print("FAILED CLIPS:", ", ".join(failed))
        return 1
    print("ALL REQUESTED CLIPS OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
