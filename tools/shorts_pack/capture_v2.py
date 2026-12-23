"""Human-feeling target-tracking gameplay capturer + foley logger (v2).

Replaces blind sine-wave inputs with real enemy-seeking/flick-aim drivers and
writes millisecond-accurate ``*.foley.json`` event logs so audio hits EVERY shot,
hitmarker, kill, and reload on the exact frame.

Usage:
    python tools/shorts_pack/capture_v2.py --all
    python tools/shorts_pack/capture_v2.py m6_train m6_train_sw mobile_m6
    python tools/shorts_pack/capture_v2.py --clip m6_train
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
OUT_RAW = ROOT / "outputs" / "shorts_pack" / "raw"
TRACE_PATH = OUT_RAW / "m6_train_trace.json"
JUL_COMMIT = "310c385"
SCRATCH_WORKTREE = Path(tempfile.gettempdir()) / "aca_jul20_v2"
FPS = 30


def _ffmpeg() -> str:
    for cand in (os.environ.get("FFMPEG"), shutil.which("ffmpeg")):
        if cand and os.path.exists(cand):
            return cand
    raise RuntimeError("ffmpeg not found on PATH")


def _open_enc(out_mp4: Path, w: int, h: int, fps: int = FPS) -> subprocess.Popen:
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


def _close_enc(proc: subprocess.Popen, out_mp4: Path) -> None:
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
    class _K:
        def __init__(self, active):
            self._a = set(active)

        def __getitem__(self, k):
            return k in self._a

        def __len__(self):
            return 512

    return _K(pressed)


def _wrap_deg(a: float) -> float:
    return (a + 180.0) % 360.0 - 180.0


def _bootstrap(*, renderer: str = "gl", platform: str | None = None):
    os.chdir(ROOT)
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["SDL_AUDIODRIVER"] = "dummy"
    os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
    os.environ["ACA_FREEZE"] = "1"
    os.environ["ACARISTAN_RENDERER"] = renderer
    if platform:
        os.environ["ACA_PLATFORM"] = platform
    else:
        os.environ.pop("ACA_PLATFORM", None)
    if str(ROOT / "src") not in sys.path:
        sys.path.insert(0, str(ROOT / "src"))

    tmp = Path(tempfile.mkdtemp(prefix="aca_cap_v2_"))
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
# M6 Border Train: spring-damped human FPS aim + foley log + replayable trace
# ---------------------------------------------------------------------------
def cap_m6_train(out_mp4: Path, *, renderer: str = "gl", mobile: bool = False, replay_trace: bool = False) -> None:
    platform = "mobile" if mobile else None
    pygame, cfg = _bootstrap(renderer=renderer, platform=platform)
    from engine.core import pin_wall, unpin_wall
    from core.state import STATE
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
    sc = train3d.scene()

    # Warm up until guards have entered the yard & player has control!
    warmup_frames = 85  # ~2.8 s -> guards visibly active in carriage yard
    for _ in range(warmup_frames):
        pin_wall(t_ms)
        pygame.mouse.get_rel = lambda: (0, 0)
        pygame.mouse.get_pos = lambda: (cfg.WIDTH // 2, cfg.HEIGHT // 2)
        pygame.mouse.get_pressed = lambda: (False, False, False)
        for _s in range(2):
            train3d.update(_fake_keys(), (cfg.WIDTH // 2, cfg.HEIGHT // 2))
            t_ms += 16
            pin_wall(t_ms)

    trace_in = None
    if replay_trace and TRACE_PATH.exists():
        trace_in = json.loads(TRACE_PATH.read_text(encoding="utf-8"))

    n_frames = len(trace_in) if trace_in is not None else (210 if renderer == "gl" else 120)
    trace_out = []
    events = []
    prev_shots = int(getattr(STATE, "shots_fired", 0))
    prev_hits = int(getattr(STATE, "shots_hit", 0))
    prev_kills = int(getattr(sc, "kills", 0))
    prev_reload = bool(getattr(sc, "reloading", False))

    # Human aim state: smooth flick + gentle micro-sway + burst control
    yaw_vel = 0.0
    pitch_vel = 0.0
    burst_rem = 0
    burst_cd = 0
    locked_slot = None
    proc = _open_enc(out_mp4, W, H)

    for idx in range(n_frames):
        pin_wall(t_ms)
        t_s = idx / float(FPS)

        if trace_in is not None:
            rec = trace_in[idx]
            sc.yaw = float(rec["yaw"])
            sc.pitch = float(rec["pitch"])
            ads = bool(rec["ads"])
            firing = bool(rec["fire"])
            move_key = rec.get("move")
            held = [getattr(pygame, move_key)] if move_key else []
        else:
            # Find closest live visible guard in front hemisphere
            eye, _, _ = sc._eye()
            cands = []
            for g in sc.guards:
                if not (g.get("alive") and g.get("active") and not g.get("hidden")):
                    continue
                gx, gy, gz = g["pos"]
                dx, dy, dz = gx - eye[0], (gy + 1.20) - eye[1], gz - eye[2]
                dist = math.hypot(dx, dz)
                if dist < 2.0 or dist > 55.0:
                    continue
                tyaw = math.degrees(math.atan2(dx, -dz)) - float(getattr(sc, "recoil_y", 0.0))
                tpitch = math.degrees(math.atan2(dy, dist)) - float(getattr(sc, "recoil_p", 0.0))
                err = abs(_wrap_deg(tyaw - sc.yaw)) + abs(tpitch - sc.pitch)
                # Sticky target preference so we finish a guard before flicking!
                score = dist * 0.15 + err * (0.45 if g.get("slot") == locked_slot else 1.0)
                cands.append((score, g, tyaw, tpitch, dist))
            if cands:
                cands.sort(key=lambda x: x[0])
                _score, tgt, tyaw, tpitch, dist = cands[0]
                if tgt.get("slot") != locked_slot:
                    locked_slot = tgt.get("slot")
                    burst_cd = 4  # tiny human target-acquisition reaction beat
                # Human micro-drift so aim feels alive, never laser-robotic
                tyaw += 0.25 * math.sin(t_s * 3.1 + idx * 0.01)
                tpitch += 0.16 * math.cos(t_s * 2.4)
                dyaw = _wrap_deg(tyaw - sc.yaw)
                dpitch = tpitch - sc.pitch
                # Crisp human flick (fast snap onto real guard, soft settle)
                yaw_vel = yaw_vel * 0.35 + dyaw * 0.42
                pitch_vel = pitch_vel * 0.35 + dpitch * 0.42
                sc.yaw = float(sc.yaw + max(-9.5, min(9.5, yaw_vel)))
                sc.pitch = float(max(-22.0, min(22.0, sc.pitch + max(-5.5, min(5.5, pitch_vel)))))
                ang_err = math.hypot(_wrap_deg(tyaw - sc.yaw), tpitch - sc.pitch)
                ads = ang_err < 18.0
                if burst_cd > 0:
                    burst_cd -= 1
                    firing = False
                elif burst_rem > 0:
                    firing = ang_err < 6.0
                    burst_rem -= 1
                    if burst_rem == 0:
                        burst_cd = 5  # crisp reset between bursts
                elif ang_err < 4.5:
                    burst_rem = 5
                    firing = True
                else:
                    firing = False
            else:
                ads = False
                firing = False
                sc.yaw = float(sc.yaw + 0.18 * math.sin(t_s * 1.4))

            # Subtle human cover-strafe rhythm (never robotically locked in place)
            phase = (idx // 38) % 4
            if phase == 0:
                move_key, held = "K_d", [pygame.K_d]
            elif phase == 2:
                move_key, held = "K_a", [pygame.K_a]
            else:
                move_key, held = None, []
            trace_out.append({
                "yaw": round(float(sc.yaw), 3),
                "pitch": round(float(sc.pitch), 3),
                "ads": ads,
                "fire": firing,
                "move": move_key,
            })

        # Keep ammo topped only after a real reload finishes so action never stalls
        if mobile and ov is not None:
            # Make touch overlay visibly respond to live aiming/firing!
            ov._ads_toggled = ads
            ov._stick_dx = 0.65 if "K_d" in held else (-0.65 if "K_a" in held else 0.0)
            ov._stick_finger = 1 if held else None

        pygame.mouse.get_rel = lambda: (0, 0)
        pygame.mouse.get_pos = lambda: (cfg.WIDTH // 2, cfg.HEIGHT // 2)
        pygame.mouse.get_pressed = lambda f=firing, a=ads: (f, a, False)
        cfg.get_mouse_pressed = lambda f=firing, a=ads: (f, a, False)
        # Keep ADS responsive & realistic on human flicks
        sc.ads = min(1.0, max(0.0, sc.ads + (0.28 if ads else -0.22)))
        for _s in range(2):
            train3d.update(_fake_keys(held), (cfg.WIDTH // 2, cfg.HEIGHT // 2))
            if firing:
                sc.fire_once()
            t_ms += 16
            pin_wall(t_ms)

        # Log exact frame-synced combat events!
        cur_shots = int(getattr(STATE, "shots_fired", 0))
        cur_hits = int(getattr(STATE, "shots_hit", 0))
        cur_kills = int(getattr(sc, "kills", 0))
        cur_reload = bool(getattr(sc, "reloading", False))
        if cur_shots > prev_shots:
            events.append({"t": round(t_s, 3), "kind": "player_shot"})
        if cur_hits > prev_hits:
            events.append({"t": round(t_s, 3), "kind": "hit"})
        if cur_kills > prev_kills:
            events.append({"t": round(t_s, 3), "kind": "kill"})
        if cur_reload and not prev_reload:
            events.append({"t": round(t_s, 3), "kind": "reload"})
        prev_shots, prev_hits, prev_kills, prev_reload = cur_shots, cur_hits, cur_kills, cur_reload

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
    _close_enc(proc, out_mp4)
    if not replay_trace and renderer == "gl" and not mobile:
        TRACE_PATH.write_text(json.dumps(trace_out), encoding="utf-8")
        foley_path = out_mp4.with_suffix(".foley.json")
        foley_path.write_text(json.dumps({
            "shots": sum(1 for e in events if e["kind"] == "player_shot"),
            "hits": sum(1 for e in events if e["kind"] == "hit"),
            "kills": sum(1 for e in events if e["kind"] == "kill"),
            "events": events,
        }, indent=2), encoding="utf-8")
        print(f"[m6_train] {n_frames} frames | shots={sum(1 for e in events if e['kind']=='player_shot')} "
              f"hits={sum(1 for e in events if e['kind']=='hit')} kills={sum(1 for e in events if e['kind']=='kill')} -> {out_mp4}")
    else:
        print(f"[{out_mp4.stem}] {n_frames} frames (replay={replay_trace}) -> {out_mp4}")


# ---------------------------------------------------------------------------
# July 20, 2026 commit 310c385: REAL target-seeking & firing driver!
# ---------------------------------------------------------------------------
def _ensure_jul_worktree() -> Path:
    if (SCRATCH_WORKTREE / "acaristan.py").exists():
        return SCRATCH_WORKTREE
    if SCRATCH_WORKTREE.exists():
        subprocess.run(["git", "worktree", "remove", "--force", str(SCRATCH_WORKTREE)], cwd=ROOT, check=False)
    subprocess.run(["git", "worktree", "add", "--detach", str(SCRATCH_WORKTREE), JUL_COMMIT], cwd=ROOT, check=True)
    return SCRATCH_WORKTREE


def cap_jul20(out_mp4: Path) -> None:
    wt = _ensure_jul_worktree()
    foley_out = out_mp4.with_suffix(".foley.json")
    driver = f"""
import os, sys, math, json, subprocess, tempfile
os.chdir({str(wt)!r})
os.environ['SDL_VIDEODRIVER'] = 'dummy'
os.environ['SDL_AUDIODRIVER'] = 'dummy'
os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = '1'
sys.path.insert(0, {str(wt)!r})

import pygame, config, save_system
tmp = tempfile.mkdtemp(prefix='jul20_v2_')
save_system.SAVE_FILE = os.path.join(tmp, 'save_data.json')
import game_core as gc
from state import STATE
import mission

gc.start_mission()
STATE.active_mission = 'MISSION1'
STATE.dialogue_active = False

class _K:
    def __init__(self, a): self._a = set(a)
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

events = []
prev_shots = int(getattr(STATE, 'shots_fired', 0))
prev_enemies = len(STATE.enemies)
aim_sx, aim_sy = W // 2, H // 2
n_frames = 180

for idx in range(n_frames):
    t_s = idx / float({FPS})
    p = STATE.player
    px, py = float(p.rect.centerx), float(p.rect.centery)
    cx = float(getattr(STATE, 'camera_x', 0.0))
    cy = float(getattr(STATE, 'camera_y', 0.0))

    live = [e for e in STATE.enemies if getattr(e, 'alive', True) and getattr(e, 'hp', 1) > 0]
    held = []
    firing = False
    if live:
        tgt = min(live, key=lambda e: math.hypot(e.rect.centerx - px, e.rect.centery - py))
        ex, ey = float(tgt.rect.centerx), float(tgt.rect.centery)
        dx, dy = ex - px, ey - py
        dist = math.hypot(dx, dy)
        # Walk toward target with slight strafe when close so it looks human!
        if dist > 155:
            if dx > 14: held.append(pygame.K_d)
            elif dx < -14: held.append(pygame.K_a)
            if dy > 14: held.append(pygame.K_s)
            elif dy < -14: held.append(pygame.K_w)
        else:
            # Tactical side-strafe!
            if (idx // 20) % 2 == 0:
                held.append(pygame.K_w if abs(dx) > abs(dy) else pygame.K_d)
            else:
                held.append(pygame.K_s if abs(dx) > abs(dy) else pygame.K_a)
        # Smooth spring aim straight at enemy screen position
        tx_s = max(10, min(W - 10, ex - cx))
        ty_s = max(10, min(H - 10, ey - cy))
        aim_sx = aim_sx + (tx_s - aim_sx) * 0.35
        aim_sy = aim_sy + (ty_s - aim_sy) * 0.35
        err = math.hypot(tx_s - aim_sx, ty_s - aim_sy)
        # Clean human semi-auto pistol taps when aligned & in sight
        firing = (dist < 420 and err < 26 and (idx % 9 in (0, 1)))
    else:
        held.append(pygame.K_d)

    pygame.mouse.get_pos = lambda a=int(aim_sx), b=int(aim_sy): (a, b)
    pygame.mouse.get_pressed = lambda f=firing: (f, False, False)
    for _ in range(2):
        mission.game_update(_K(held))
    cur_shots = int(getattr(STATE, 'shots_fired', 0))
    cur_enemies = len([e for e in STATE.enemies if getattr(e, 'alive', True) and getattr(e, 'hp', 1) > 0])
    if cur_shots > prev_shots:
        events.append({{'t': round(t_s, 3), 'kind': 'player_shot'}})
    if cur_enemies < prev_enemies:
        events.append({{'t': round(t_s, 3), 'kind': 'kill'}})
    prev_shots = cur_shots
    prev_enemies = cur_enemies

    config.screen.fill((0, 0, 0))
    mission.game_draw(int(STATE.camera_x), int(STATE.camera_y))
    proc.stdin.write(pygame.image.tobytes(config.screen, 'RGB'))

proc.stdin.close()
rc = proc.wait()
if rc != 0:
    raise SystemExit(rc)
open({str(foley_out)!r}, 'w', encoding='utf-8').write(json.dumps({{
    'shots': sum(1 for e in events if e['kind'] == 'player_shot'),
    'kills': sum(1 for e in events if e['kind'] == 'kill'),
    'events': events,
}}, indent=2))
print('[jul20 v2]', n_frames, 'frames | shots=', sum(1 for e in events if e['kind']=='player_shot'), 'kills=', sum(1 for e in events if e['kind']=='kill'))
"""
    res = subprocess.run([sys.executable, "-c", driver], cwd=str(wt))
    if res.returncode != 0:
        raise RuntimeError(f"jul20 v2 failed ({res.returncode})")


# ---------------------------------------------------------------------------
# Mobile M1 2.5D: REAL enemy-seeking target-tracking driver + touch indicator
# ---------------------------------------------------------------------------
def cap_mobile_m1(out_mp4: Path) -> None:
    pygame, cfg = _bootstrap(renderer="gl", platform="mobile")
    from engine.core import pin_wall, unpin_wall
    from core import game_core as gc
    from core.state import STATE
    from missions.m1 import draw as m1_draw, update as m1_upd
    from mobile import platform as mp, touch_overlay
    from game import topdown3d as td

    mp.apply_mobile_strings()
    W, H = 1516, 700
    ov = touch_overlay.overlay()
    ov.set_state("GAME", combat_ctx={"is_3d": False, "has_molotov": True, "has_brick": True, "can_swap_wep": True})
    pygame.display.set_mode((cfg.WIDTH, cfg.HEIGHT))
    gc.start_mission()
    STATE.active_mission = "MISSION1"
    STATE.dialogue_active = False

    # Feed real world target through topdown3d.mouse_world so 2.5D aim tracks dead-on!
    aim_w = [0.0, 0.0, False]
    _orig_mw = td.mouse_world
    td.mouse_world = lambda h=0.0: (aim_w[0], aim_w[1]) if (aim_w[2] and td.active_cam() is not None) else _orig_mw(h)

    t_ms = 2000
    pin_wall(t_ms)
    out_surf = pygame.Surface((W, H))
    events = []
    prev_shots = int(getattr(STATE, "shots_fired", 0))
    prev_enemies = len(STATE.enemies)
    n_frames = 180
    proc = _open_enc(out_mp4, W, H)

    for idx in range(n_frames):
        pin_wall(t_ms)
        t_s = idx / float(FPS)
        p = STATE.player
        px, py = float(p.rect.centerx), float(p.rect.centery)
        live = [e for e in STATE.enemies if getattr(e, "alive", True) and getattr(e, "hp", 1) > 0]
        held = []
        firing = False
        sx_stick, sy_stick = 0.0, 0.0
        if live:
            tgt = min(live, key=lambda e: math.hypot(e.rect.centerx - px, e.rect.centery - py))
            ex, ey = float(tgt.rect.centerx), float(tgt.rect.centery)
            dx, dy = ex - px, ey - py
            dist = math.hypot(dx, dy)
            if dist > 140:
                if dx > 12:
                    held.append(pygame.K_d); sx_stick = 0.7
                elif dx < -12:
                    held.append(pygame.K_a); sx_stick = -0.7
                if dy > 12:
                    held.append(pygame.K_s); sy_stick = 0.7
                elif dy < -12:
                    held.append(pygame.K_w); sy_stick = -0.7
            else:
                if (idx // 24) % 2 == 0:
                    held.append(pygame.K_d); sx_stick = 0.6
                else:
                    held.append(pygame.K_a); sx_stick = -0.6
            if not aim_w[2]:
                aim_w[0], aim_w[1], aim_w[2] = ex, ey, True
            else:
                aim_w[0] += (ex - aim_w[0]) * 0.35
                aim_w[1] += (ey - aim_w[1]) * 0.35
            err = math.hypot(ex - aim_w[0], ey - aim_w[1])
            firing = (dist < 420 and err < 32 and (idx % 8 in (0, 1)))
            if firing:
                ov._fire_stick_dx = max(-1.0, min(1.0, dx / max(1.0, dist))) * 0.75
                ov._fire_stick_dy = max(-1.0, min(1.0, dy / max(1.0, dist))) * 0.75
            else:
                ov._fire_stick_dx *= 0.5
                ov._fire_stick_dy *= 0.5
        ov._stick_dx = sx_stick
        ov._stick_dy = sy_stick
        ov._stick_finger = 1 if held else None

        pygame.mouse.get_pressed = lambda f=firing: (f, False, False)
        cfg.get_mouse_pressed = lambda f=firing: (f, False, False)
        for _ in range(2):
            m1_upd.game_update(_fake_keys(held))
            t_ms += 16
            pin_wall(t_ms)
        # Check bullet count / player fire in case STATE.shots_fired isn't incremented by m1 pistol
        cur_shots = int(getattr(STATE, "shots_fired", 0)) or len(getattr(STATE, "bullets", []))
        cur_enemies = len([e for e in STATE.enemies if getattr(e, "alive", True) and getattr(e, "hp", 1) > 0])
        if cur_shots > prev_shots:
            events.append({"t": round(t_s, 3), "kind": "player_shot"})
        if cur_enemies < prev_enemies:
            events.append({"t": round(t_s, 3), "kind": "kill"})
        prev_shots, prev_enemies = cur_shots, cur_enemies

        cfg.screen.fill((10, 12, 16))
        m1_draw.game_draw(int(STATE.camera_x), int(STATE.camera_y))
        out_surf.fill((8, 10, 14))
        out_surf.blit(cfg.screen, ((W - cfg.WIDTH) // 2, 0))
        ov.draw(out_surf)
        _write_surf(proc, out_surf)

    unpin_wall()
    _close_enc(proc, out_mp4)
    out_mp4.with_suffix(".foley.json").write_text(json.dumps({
        "shots": sum(1 for e in events if e["kind"] == "player_shot"),
        "kills": sum(1 for e in events if e["kind"] == "kill"),
        "events": events,
    }, indent=2), encoding="utf-8")
    print(f"[mobile_m1 v2] {n_frames} frames | shots={sum(1 for e in events if e['kind']=='player_shot')} "
          f"kills={sum(1 for e in events if e['kind']=='kill')} -> {out_mp4}")


# ---------------------------------------------------------------------------
# M7 Goat rescue: clean lively orchard chase (skip static intro toast!)
# ---------------------------------------------------------------------------
def cap_m7_goat(out_mp4: Path) -> None:
    pygame, cfg = _bootstrap(renderer="gl")
    from engine.core import pin_wall, unpin_wall
    from missions.m7 import farmyard

    t_ms = 2000
    pin_wall(t_ms)
    W, H = cfg.WIDTH, cfg.HEIGHT
    pygame.display.set_mode((W, H))
    canvas = pygame.Surface((W, H))
    farmyard.begin("chores", lambda: None)
    farmyard._start_rescue()
    gr = getattr(farmyard, "_RESCUE", None) or farmyard._S.get("rescue")

    # Skip past opening line so the goat is visibly running!
    for idx in range(70):
        pin_wall(t_ms)
        held = [pygame.K_d]
        if idx % 18 in (0, 1):
            held.append(pygame.K_e)
        for _ in range(2):
            farmyard.update(_fake_keys(held))
            t_ms += 16
            pin_wall(t_ms)

    n_frames = 150
    proc = _open_enc(out_mp4, W, H)
    for idx in range(n_frames):
        pin_wall(t_ms)
        held = []
        if gr is not None and hasattr(gr, "goat") and hasattr(gr, "bodi"):
            dx = float(gr.goat[0] - gr.bodi[0])
            dy = float(gr.goat[1] - gr.bodi[1])
            if dx > 8:
                held.append(pygame.K_d)
            elif dx < -8:
                held.append(pygame.K_a)
            if dy > 8:
                held.append(pygame.K_s)
            elif dy < -8:
                held.append(pygame.K_w)
            if math.hypot(dx, dy) < 65 and idx % 14 in (0, 1):
                held.append(pygame.K_e)
        else:
            held.append(pygame.K_d)
        for _ in range(2):
            farmyard.update(_fake_keys(held))
            t_ms += 16
            pin_wall(t_ms)
        canvas.fill((22, 30, 18))
        farmyard.draw(canvas)
        _write_surf(proc, canvas)
    unpin_wall()
    _close_enc(proc, out_mp4)
    print(f"[m7_goat v2] {n_frames} frames -> {out_mp4}")


DISPATCH = {
    "jul20": cap_jul20,
    "m6_train": lambda p: cap_m6_train(p, renderer="gl", mobile=False, replay_trace=False),
    "m6_train_sw": lambda p: cap_m6_train(p, renderer="software", mobile=False, replay_trace=True),
    "mobile_m6": lambda p: cap_m6_train(p, renderer="gl", mobile=True, replay_trace=True),
    "mobile_m1": cap_mobile_m1,
    "m7_goat": cap_m7_goat,
}
ALL_ORDER = ["jul20", "m6_train", "m6_train_sw", "mobile_m6", "mobile_m1", "m7_goat"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("clips", nargs="*")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--clip")
    ap.add_argument("--cleanup-worktree", action="store_true")
    args = ap.parse_args()

    OUT_RAW.mkdir(parents=True, exist_ok=True)
    if args.clip:
        DISPATCH[args.clip](OUT_RAW / f"{args.clip}.mp4")
        return 0

    targets = ALL_ORDER if args.all else args.clips
    failed = []
    for name in targets:
        print(f"=== v2 capturing {name} ===", flush=True)
        res = subprocess.run([sys.executable, __file__, "--clip", name], cwd=str(ROOT))
        if res.returncode != 0:
            failed.append(name)
    if args.cleanup_worktree and SCRATCH_WORKTREE.exists():
        subprocess.run(["git", "worktree", "remove", "--force", str(SCRATCH_WORKTREE)], cwd=ROOT, check=False)
    if failed:
        print("FAILED:", ", ".join(failed))
        return 1
    print("ALL V2 CLIPS OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
