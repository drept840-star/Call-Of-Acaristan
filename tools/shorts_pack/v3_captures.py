"""Fresh 60 fps human-scripted 2D/2.5D/UI gameplay capturer for Shorts v3.

Zero recycled footage. Every combat clip uses A* seek-and-engage targeting with
real hits/kills (no wall-bumping or blind firing), clean HUD policies, and
exact millisecond ``*.foley.json`` (plus ``*.touches.json`` for Android preview).

Usage:
    python tools/shorts_pack/v3_captures.py --all
    python tools/shorts_pack/v3_captures.py jul20_m1 dec26_m1 m7_goat_herd
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs" / "shorts_pack" / "raw_v3"
JUL_COMMIT = "310c385"
FPS = 60


def _ffmpeg() -> str:
    for cand in (os.environ.get("FFMPEG"), shutil.which("ffmpeg")):
        if cand and os.path.exists(cand):
            return cand
    raise RuntimeError("ffmpeg not found on PATH")


def _open_enc(path: Path, w: int, h: int, fps: int = FPS) -> subprocess.Popen:
    path.parent.mkdir(parents=True, exist_ok=True)
    return subprocess.Popen(
        [
            _ffmpeg(), "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
            "-c:v", "libx264", "-preset", "fast", "-crf", "17",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            str(path),
        ],
        stdin=subprocess.PIPE,
    )


def _close_enc(proc: subprocess.Popen, path: Path) -> None:
    if proc.stdin is not None:
        proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed ({rc}) for {path}")


def _write_surf(proc: subprocess.Popen, surf) -> None:
    import pygame
    assert proc.stdin is not None
    w, h = surf.get_size()
    if w % 2 or h % 2:
        surf = surf.subsurface((0, 0, w - (w % 2), h - (h % 2)))
    proc.stdin.write(pygame.image.tobytes(surf, "RGB"))


class _Keys:
    def __init__(self, active=()):
        self.down = set(active)

    def __getitem__(self, k):
        return k in self.down

    def __len__(self):
        return 512


def _bootstrap(*, platform: str | None = None):
    os.chdir(ROOT)
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["SDL_AUDIODRIVER"] = "dummy"
    os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
    os.environ["ACA_FREEZE"] = "1"
    os.environ["ACARISTAN_RENDERER"] = "gl"
    if platform:
        os.environ["ACA_PLATFORM"] = platform
    else:
        os.environ.pop("ACA_PLATFORM", None)
    if str(ROOT / "src") not in sys.path:
        sys.path.insert(0, str(ROOT / "src"))

    tmp = Path(tempfile.mkdtemp(prefix="aca_v3cap_"))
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
# 1. JULY 20, 2026 (git commit 310c385) — scripted human M1 warehouse combat
# ---------------------------------------------------------------------------
def cap_jul20_m1(out_mp4: Path) -> None:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    wt = Path(tempfile.mkdtemp(prefix="aca_jul20_v3_"))
    subprocess.run(["git", "worktree", "add", "--detach", str(wt), JUL_COMMIT],
                   cwd=str(ROOT), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        helper = wt / "_run_jul20_v3.py"
        helper.write_text(f"""
import json, math, os, subprocess, sys
os.chdir({str(wt)!r})
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
sys.path.insert(0, {str(wt)!r})
import pygame
pygame.init()
import config, game_core, mission, weapons
from state import STATE
from enemy_ai import _astar

W, H = config.WIDTH, config.HEIGHT
pygame.display.set_mode((W, H))
game_core.start_mission()
# Strip distracting minimap & hint text so flat 2D art reads crisply
STATE.show_minimap = False
if hasattr(STATE, "floating_texts"):
    STATE.floating_texts.clear()

tmap = mission.mission1_map
T = config.TILE_SIZE
grid = [[ch not in ("C", "W") for ch in row] for row in tmap]

def _px(obj):
    return float(obj.rect.centerx), float(obj.rect.centery)

def _los(ax, ay, bx, by):
    dist = math.hypot(bx - ax, by - ay)
    steps = max(4, int(dist / 16))
    for k in range(1, steps):
        u = k / steps
        tx = int((ax + (bx - ax) * u) // T)
        ty = int((ay + (by - ay) * u) // T)
        if 0 <= ty < len(grid) and 0 <= tx < len(grid[0]):
            if not grid[ty][tx]:
                return False
    return True

class _K:
    def __init__(self, d): self.d = set(d)
    def __getitem__(self, k): return k in self.d
    def __len__(self): return 512

def step_ai(idx):
    p = STATE.player
    p.hp = max(p.hp, 70)
    px, py = _px(p)
    enemies = [e for e in STATE.enemies if getattr(e, "alive", True) and getattr(e, "hp", 1) > 0]
    keys = []
    aim_x, aim_y = px + 120, py
    fire = False
    if enemies:
        enemies.sort(key=lambda e: (0 if _los(px, py, *_px(e)) else 1, math.hypot(_px(e)[0] - px, _px(e)[1] - py)))
        tgt = enemies[0]
        tx, ty = _px(tgt)
        dist = math.hypot(tx - px, ty - py)
        has_los = _los(px, py, tx, ty)
        aim_x, aim_y = tx, ty
        if has_los and dist < 500:
            if dist > 260:
                if tx > px + 16: keys.append(pygame.K_d)
                elif tx < px - 16: keys.append(pygame.K_a)
                if ty > py + 16: keys.append(pygame.K_s)
                elif ty < py - 16: keys.append(pygame.K_w)
            else:
                if (idx // 30) % 2 == 0:
                    keys.append(pygame.K_d if abs(ty - py) > abs(tx - px) else pygame.K_s)
                else:
                    keys.append(pygame.K_a if abs(ty - py) > abs(tx - px) else pygame.K_w)
            fire = (idx % 12) == 0
        else:
            path = _astar((px, py), (tx, ty), grid)
            if path and len(path) > 1:
                wx, wy = path[min(2, len(path) - 1)]
                wx, wy = wx * T + T * 0.5, wy * T + T * 0.5
                if wx > px + 10: keys.append(pygame.K_d)
                elif wx < px - 10: keys.append(pygame.K_a)
                if wy > py + 10: keys.append(pygame.K_s)
                elif wy < py - 10: keys.append(pygame.K_w)
                aim_x, aim_y = wx, wy
            else:
                if tx > px: keys.append(pygame.K_d)
                else: keys.append(pygame.K_a)
                if ty > py: keys.append(pygame.K_s)
                else: keys.append(pygame.K_w)
    cam_x = getattr(STATE, "camera_x", px - W // 2)
    cam_y = getattr(STATE, "camera_y", py - H // 2)
    mx = int(max(10, min(W - 10, aim_x - cam_x)))
    my = int(max(10, min(H - 10, aim_y - cam_y)))
    pygame.mouse.set_pos((mx, my))
    config.get_scaled_mouse = lambda: (mx, my)
    mission.get_scaled_mouse = lambda: (mx, my)
    p.angle = math.atan2(aim_y - py, aim_x - px)
    mission.game_update(_K(keys))
    if fire:
        p.angle = math.atan2(aim_y - py, aim_x - px)
        weapons.handle_shoot()
    return fire

# Warm up until player reaches first visible guard (max 360 ticks)
for w_i in range(360):
    px, py = _px(STATE.player)
    enemies = [e for e in STATE.enemies if getattr(e, "alive", True) and getattr(e, "hp", 1) > 0]
    if enemies and any(_los(px, py, *_px(e)) and math.hypot(_px(e)[0] - px, _px(e)[1] - py) < 420 for e in enemies):
        break
    step_ai(w_i)
    if hasattr(STATE, "floating_texts"):
        STATE.floating_texts.clear()

proc = subprocess.Popen([
    {_ffmpeg()!r}, "-y", "-v", "error",
    "-f", "rawvideo", "-pix_fmt", "rgb24",
    "-s", f"{{W}}x{{H}}", "-r", "60", "-i", "-",
    "-c:v", "libx264", "-preset", "fast", "-crf", "17",
    "-pix_fmt", "yuv420p", "-movflags", "+faststart",
    {str(out_mp4)!r},
], stdin=subprocess.PIPE)

events = []
prev_shots = int(getattr(STATE, "shots_fired", 0))
prev_hits = int(getattr(STATE, "shots_hit", 0))
prev_alive = sum(1 for e in STATE.enemies if getattr(e, "alive", True) and getattr(e, "hp", 1) > 0)
for idx in range(360):  # 6.0 s @ 60 fps
    step_ai(idx)
    cur_shots = int(getattr(STATE, "shots_fired", 0))
    cur_hits = int(getattr(STATE, "shots_hit", 0))
    cur_alive = sum(1 for e in STATE.enemies if getattr(e, "alive", True) and getattr(e, "hp", 1) > 0)
    t_s = round(idx / 60.0, 4)
    if cur_shots > prev_shots:
        events.append({{"t": t_s, "kind": "shot"}})
    if cur_hits > prev_hits:
        events.append({{"t": t_s, "kind": "hit"}})
    if cur_alive < prev_alive:
        events.append({{"t": t_s, "kind": "kill"}})
    prev_shots, prev_hits, prev_alive = cur_shots, cur_hits, cur_alive
    cam_x = int(getattr(STATE, "camera_x", 0))
    cam_y = int(getattr(STATE, "camera_y", 0))
    mission.game_draw(cam_x, cam_y)
    proc.stdin.write(pygame.image.tobytes(config.screen, "RGB"))

proc.stdin.close()
rc = proc.wait()
assert rc == 0, f"ffmpeg rc={{rc}}"
foley = {str(out_mp4.with_suffix(".foley.json"))!r}
with open(foley, "w", encoding="utf-8") as fh:
    json.dump({{"fps": 60, "events": events}}, fh)
print(f"[OK jul20_m1] shots={{sum(1 for e in events if e['kind']=='shot')}} kills={{sum(1 for e in events if e['kind']=='kill')}}")
""", encoding="utf-8")
        subprocess.run([sys.executable, str(helper)], check=True)
    finally:
        subprocess.run(["git", "worktree", "remove", "--force", str(wt)],
                       cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        shutil.rmtree(wt, ignore_errors=True)


# ---------------------------------------------------------------------------
# 2 & 3 & 8: Current 2.5D M1 / M3 / Mobile-M1 using proven A* Driver
# ---------------------------------------------------------------------------
def _cap_25d_driver(out_mp4: Path, *, mission_key: str, mobile: bool = False, seconds: float = 6.0) -> None:
    pygame, cfg = _bootstrap(platform="mobile" if mobile else None)
    if str(ROOT / "tools") not in sys.path:
        sys.path.insert(0, str(ROOT / "tools"))
    import record_fresh_action as RFA
    from core import game_core as gc
    from core.state import STATE
    from engine.core import pin_wall, unpin_wall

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

    pygame.display.set_mode((W, H))
    out_surf = pygame.Surface((W, H))
    RFA.apply_hud_policy("bare" if not mobile else "clean")

    if mission_key == "m1":
        from missions.m1.map import mission1_map
        gc.start_mission(preserve_timer=True)
        tmap, solids = mission1_map, ("C", "W")
    else:
        from missions.m3 import maps as m3maps
        gc.start_mission3_archives_checkpoint(preserve_timer=True)
        tmap, solids = m3maps.MISSION3_ARCHIVES_MAP, ("C", "B", "S")

    RFA._BARE_MODE[0] = (not mobile)
    RFA.strip_after_boot()
    router = RFA.Router(tmap, solids)
    driver = RFA.Driver(router, ghost_filter=(not mobile))

    # Warm up until first combat engagement starts (real guard in view!)
    for _ in range(420):
        pin_wall(t_ms)
        driver.tick()
        RFA.strip_after_boot()
        t_ms += 16
        if driver.engaged_tick >= 0 or getattr(STATE, "shots_fired", 0) >= 1:
            break

    n_frames = int(round(seconds * FPS))
    proc = _open_enc(out_mp4, W, H, fps=FPS)
    events = []
    touches_log = []
    prev_shots = int(getattr(STATE, "shots_fired", 0))
    prev_hits = int(getattr(STATE, "shots_hit", 0))
    prev_kills = int(driver.kills)

    for idx in range(n_frames):
        pin_wall(t_ms)
        driver.tick()
        keys = driver.keys
        t_s = round(idx / float(FPS), 4)
        cur_shots = int(getattr(STATE, "shots_fired", 0))
        cur_hits = int(getattr(STATE, "shots_hit", 0))
        cur_kills = int(driver.kills)
        if cur_shots > prev_shots:
            events.append({"t": t_s, "kind": "shot"})
        if cur_hits > prev_hits:
            events.append({"t": t_s, "kind": "hit"})
        if cur_kills > prev_kills:
            events.append({"t": t_s, "kind": "kill"})
        fired_now = cur_shots > prev_shots
        prev_shots, prev_hits, prev_kills = cur_shots, cur_hits, cur_kills

        # Compute stick vector for animated Android touch ripples
        sx = (1.0 if keys[pygame.K_d] else 0.0) - (1.0 if keys[pygame.K_a] else 0.0)
        sy = (1.0 if keys[pygame.K_s] else 0.0) - (1.0 if keys[pygame.K_w] else 0.0)
        mag = math.hypot(sx, sy)
        if mag > 1.0:
            sx /= mag
            sy /= mag
        touches_log.append({"sx": round(sx, 2), "sy": round(sy, 2), "fire": bool(fired_now)})

        gc.game_draw(int(driver.cam[0]), int(driver.cam[1]))
        if not mobile:
            RFA.apply_bare_mask()
            _write_surf(proc, cfg.screen)
        else:
            out_surf.fill((8, 10, 14))
            scaled = pygame.transform.smoothscale(cfg.screen, (W, H))
            out_surf.blit(scaled, (0, 0))
            if ov is not None:
                ov.draw(out_surf)
            _write_surf(proc, out_surf)
        t_ms += 16

    _close_enc(proc, out_mp4)
    unpin_wall()
    out_mp4.with_suffix(".foley.json").write_text(json.dumps({"fps": FPS, "events": events}), encoding="utf-8")
    if mobile:
        out_mp4.with_suffix(".touches.json").write_text(json.dumps({"fps": FPS, "frames": touches_log}), encoding="utf-8")
    print(f"[OK {out_mp4.stem}] shots={sum(1 for e in events if e['kind']=='shot')} hits={sum(1 for e in events if e['kind']=='hit')} kills={sum(1 for e in events if e['kind']=='kill')}")


# ---------------------------------------------------------------------------
# 4. M3 Retro Hacking OS — LIVE typing login -> upload bar surging -> LIVE!
# ---------------------------------------------------------------------------
def cap_m3_os_live(out_mp4: Path) -> None:
    pygame, cfg = _bootstrap()
    from engine.core import pin_wall, unpin_wall
    from ui import upload_os as UO

    W, H = cfg.WIDTH, cfg.HEIGHT
    pygame.display.set_mode((W, H))
    surf = pygame.Surface((W, H))
    t_ms = 2000
    pin_wall(t_ms)
    UO.start_upload_os(profile=UO.PROFILE_M3)
    # Jump straight past empty green boot flash into LOGIN typing!
    UO._os_phase = UO.PHASE_LOGIN
    UO._login_password = ""
    UO._os_timer = 0

    proc = _open_enc(out_mp4, W, H, fps=FPS)
    pw = "VOSTRAL"
    n_frames = int(round(3.6 * FPS))  # 3.6 s @ 60 fps
    for idx in range(n_frames):
        pin_wall(t_ms)
        t_s = idx / float(FPS)
        # 0.00..0.85s: live type VOSTRAL character by character
        if t_s < 0.85:
            want = min(len(pw), int(t_s / 0.11) + 1)
            UO._login_password = pw[:want]
        # 0.85..1.25s: file picker with 3 Vostral files highlighted
        elif t_s < 1.28:
            if UO._os_phase != UO.PHASE_FILE_PICKER:
                UO._os_phase = UO.PHASE_FILE_PICKER
                UO._os_timer = 0
                if hasattr(UO, "_selected_files"):
                    UO._selected_files = {0, 1, 2}
        # 1.28..2.95s: upload progress surging smoothly 0.05 -> 1.00!
        elif t_s < 2.95:
            if UO._os_phase != UO.PHASE_UPLOAD:
                UO._os_phase = UO.PHASE_UPLOAD
                UO._os_timer = 0
            prog = (t_s - 1.28) / (2.95 - 1.28)
            UO._upload_progress = min(0.999, 0.05 + 0.95 * (prog ** 0.85))
            msgs = getattr(UO, "UPLOAD_STATUS_MESSAGES", [])
            if msgs:
                UO._upload_status_idx = min(len(msgs) - 1, int(UO._upload_progress * len(msgs)))
        # 2.95..3.60s: UPLOAD COMPLETE!
        else:
            UO._upload_progress = 1.0
            UO._os_phase = UO.PHASE_DONE
        UO.update_upload_os(_Keys(), (W // 2, H // 2))
        surf.fill((4, 12, 8))
        UO.draw_upload_os(surf)
        _write_surf(proc, surf)
        t_ms += 16

    _close_enc(proc, out_mp4)
    unpin_wall()
    print(f"[OK {out_mp4.stem}]")


# ---------------------------------------------------------------------------
# 5. M7 Goat Rescue — ACTIVE orchard chase (visible goat running, ZERO dialogue!)
# ---------------------------------------------------------------------------
def cap_m7_goat_herd(out_mp4: Path) -> None:
    pygame, cfg = _bootstrap()
    from core.state import STATE
    from engine.core import pin_wall, unpin_wall
    from missions.m7 import farmyard as FY
    from missions.m7 import goat_rescue as GR

    W, H = cfg.WIDTH, cfg.HEIGHT
    pygame.display.set_mode((W, H))
    surf = pygame.Surface((W, H))
    t_ms = 2000
    pin_wall(t_ms)
    FY.begin("chores", lambda: None)
    FY._start_rescue()
    gr = FY._RESCUE
    assert gr is not None, "GoatRescue not started"

    # Jump straight into active herding in the unlocked sunlit east orchard!
    gr.ditch_revealed = True
    gr.reveal_wipe = 1.0
    gr.reveal_bars = 0.0
    gr.phase = "herd"
    gr.lines = []
    gr.toast = ("", 0)
    gr.route_index = 1
    gr.goat = GR.vec(GR.HOMEWARD[0])
    gr.bodi = GR.vec((GR.HOMEWARD[0][0] + 1.5, GR.HOMEWARD[0][1] + 0.25))
    # Put Biribel right behind the goat so both stay centered together in frame!
    p = STATE.player
    p.rect.center = (round(gr.goat.x + 86.0), round(gr.goat.y + 14.0))
    if "pos" in FY._S:
        FY._S["pos"] = pygame.Vector2(p.rect.topleft)
    if hasattr(gr, "camera"):
        gr.camera = gr._camera_target()

    proc = _open_enc(out_mp4, W, H, fps=FPS)
    n_frames = int(round(4.5 * FPS))
    for idx in range(n_frames):
        pin_wall(t_ms)
        gr.lines = []
        gr.toast = ("", 0)
        # Walk Biribel smoothly after the running goat (keeping ~85 px behind)
        dx = gr.goat.x - p.rect.centerx
        dy = gr.goat.y - p.rect.centery
        held = []
        if dx < -36: held.append(pygame.K_a)
        elif dx > 36: held.append(pygame.K_d)
        if dy < -24: held.append(pygame.K_w)
        elif dy > 24: held.append(pygame.K_s)
        gr.update(_Keys(held))
        gr.lines = []
        surf.fill((0, 0, 0))
        gr.draw(surf)
        _write_surf(proc, surf)
        t_ms += 16

    _close_enc(proc, out_mp4)
    unpin_wall()
    print(f"[OK {out_mp4.stem}] goat_end=({gr.goat.x:.0f},{gr.goat.y:.0f})")


# ---------------------------------------------------------------------------
# 6. M7 Tractor Minigame — real red tractor driving across sunny farmyard!
# ---------------------------------------------------------------------------
def cap_m7_tractor_live(out_mp4: Path) -> None:
    pygame, cfg = _bootstrap()
    from engine.core import pin_wall, unpin_wall
    from missions.m7 import farmyard as FY

    W, H = cfg.WIDTH, cfg.HEIGHT
    pygame.display.set_mode((W, H))
    surf = pygame.Surface((W, H))
    t_ms = 2000
    pin_wall(t_ms)
    FY.begin("prep", lambda: None)
    FY._S["lines"] = []
    FY._h_tractor()
    FY._S["toast"] = ("", 0)

    key_map = {"w": pygame.K_w, "a": pygame.K_a, "s": pygame.K_s, "d": pygame.K_d}
    proc = _open_enc(out_mp4, W, H, fps=FPS)
    n_frames = int(round(3.6 * FPS))
    for idx in range(n_frames):
        pin_wall(t_ms)
        FY._S["lines"] = []
        FY._S["toast"] = ("", 0)
        puz = FY._S.get("drive")
        held = []
        if puz is not None and puz.i < len(puz.route):
            req = puz.route[puz.i][6]
            if getattr(puz, "state", "") == "handbrake":
                held.append(pygame.K_SPACE)
            elif getattr(puz, "speed", 0.0) < 0.56:
                held.append(key_map[req])
            # Update puzzle directly with keydown/up
            puz.held = {req} if key_map[req] in held else set()
            puz.braking = (pygame.K_SPACE in held)
        FY.update(_Keys(held))
        surf.fill((0, 0, 0))
        FY.draw(surf)
        _write_surf(proc, surf)
        t_ms += 16

    _close_enc(proc, out_mp4)
    unpin_wall()
    print(f"[OK {out_mp4.stem}]")


# ---------------------------------------------------------------------------
# 7. M7 Radio Choice — dramatic DUTY vs REVENGE frequency flip!
# ---------------------------------------------------------------------------
def cap_m7_choice_live(out_mp4: Path) -> None:
    pygame, cfg = _bootstrap()
    from engine.core import pin_wall, unpin_wall
    from missions.m7 import choice as CH

    W, H = cfg.WIDTH, cfg.HEIGHT
    pygame.display.set_mode((W, H))
    surf = pygame.Surface((W, H))
    t_ms = 2000
    pin_wall(t_ms)
    CH.begin(lambda route: None)

    proc = _open_enc(out_mp4, W, H, fps=FPS)
    n_frames = int(round(3.2 * FPS))
    for idx in range(n_frames):
        pin_wall(t_ms)
        if idx == 36:
            CH._select(1)
        elif idx == 96:
            CH._select(0)
        elif idx == 148:
            CH._select(1)
        CH.update(_Keys())
        surf.fill((0, 0, 0))
        CH.draw(surf)
        _write_surf(proc, surf)
        t_ms += 16

    _close_enc(proc, out_mp4)
    unpin_wall()
    print(f"[OK {out_mp4.stem}]")


TARGETS = {
    "jul20_m1": lambda: cap_jul20_m1(OUT / "jul20_m1.mp4"),
    "dec26_m1": lambda: _cap_25d_driver(OUT / "dec26_m1.mp4", mission_key="m1", mobile=False, seconds=5.5),
    "m3_archives_25d": lambda: _cap_25d_driver(OUT / "m3_archives_25d.mp4", mission_key="m3", mobile=False, seconds=4.5),
    "m3_os_live": lambda: cap_m3_os_live(OUT / "m3_os_live.mp4"),
    "m7_goat_herd": lambda: cap_m7_goat_herd(OUT / "m7_goat_herd.mp4"),
    "m7_tractor_live": lambda: cap_m7_tractor_live(OUT / "m7_tractor_live.mp4"),
    "m7_choice_live": lambda: cap_m7_choice_live(OUT / "m7_choice_live.mp4"),
    "mobile_m1_live": lambda: _cap_25d_driver(OUT / "mobile_m1_live.mp4", mission_key="m1", mobile=True, seconds=6.0),
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="*")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--clip", default=None)
    args = ap.parse_args()

    if args.clip:
        TARGETS[args.clip]()
        return 0

    todo = list(TARGETS.keys()) if (args.all or not args.names) else args.names
    for name in todo:
        print(f"=== Capturing {name} ===", flush=True)
        subprocess.run([sys.executable, str(Path(__file__).resolve()), "--clip", name], check=True)
    print("V3 CAPTURES OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
