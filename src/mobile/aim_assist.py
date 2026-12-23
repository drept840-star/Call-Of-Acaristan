"""Mobile aim assist, 2D/2.5D twin-stick aim projection, 3D reticle magnetism, and target-lock HUD.

Kept strictly free of ``missions.*`` imports (reads ``core.state.STATE``,
``core.user_settings.SETTINGS``, and ``game.topdown3d`` only) so architecture
boundaries stay clean.
"""
from __future__ import annotations

import math
import time

import pygame

from core.config import HEIGHT, WIDTH
from core.state import STATE
from core.user_settings import SETTINGS

# Live target-lock indicator state rendered on the 1000x700 canvas.
_LOCK: dict = {
    "active": False,
    "sx": 0.0,
    "sy": 0.0,
    "strong": False,
    "dist": 0.0,
    "is_3d": False,
    "ts": 0.0,
}

# Persistent aim & sticky-target state in 2D/2.5D and 3D modes.
_LAST_AIM_ANGLE: float = 0.0
_HAS_LAST_AIM: bool = False
_LOCKED_2D_ID: int | None = None
_LOCKED_2D_POS: tuple[float, float] | None = None
_LAST_FIRE_TS: float = 0.0
_LOCKED_3D_ID: int | None = None

# Manual twin-stick engagement deadzone (matches TouchOverlay._FIRE_DEADZONE).
_STICK_ENGAGE_MAG = 0.28
# Brief post-fire lock hold (seconds) so rapid pistol taps do not whip back to move dir.
_POST_FIRE_HOLD_S = 0.35


def clear_lock() -> None:
    global _LOCKED_2D_ID, _LOCKED_2D_POS, _LOCKED_3D_ID
    _LOCK["active"] = False
    _LOCK["strong"] = False
    _LOCK["is_3d"] = False
    _LOCKED_2D_ID = None
    _LOCKED_2D_POS = None
    _LOCKED_3D_ID = None


def lock_state() -> dict:
    return dict(_LOCK)


def locked_enemy_2d() -> tuple[float, float] | None:
    """Return locked 2D enemy world (x, y) if currently active, else None."""
    if not _LOCK.get("active") or _LOCK.get("is_3d"):
        return None
    return _LOCKED_2D_POS


def _solid_walls_2d() -> list:
    walls = getattr(STATE, "walls", None) or ()
    doors = getattr(STATE, "doors", None) or ()
    if not doors:
        return list(walls)
    out = list(walls)
    for d in doors:
        if not getattr(d, "is_open", False):
            r = getattr(d, "rect", None)
            if r is not None:
                out.append(r)
    return out


def _has_los(x0: float, y0: float, x1: float, y1: float, walls: list) -> bool:
    if not walls:
        return True
    p0 = (x0, y0)
    p1 = (x1, y1)
    for w in walls:
        try:
            if w.clipline(p0, p1):
                return False
        except Exception:
            continue
    return True


def _angle_diff(target: float, current: float) -> float:
    return math.atan2(math.sin(target - current), math.cos(target - current))


def _world_to_canvas_2d(
    wx: float,
    wy: float,
    cam_x: float,
    cam_y: float,
    *,
    h: float = 1.2,
) -> tuple[float, float]:
    """Project sim-pixel (wx, wy) to 1000x700 canvas coords (exact inverse of topdown3d.mouse_world)."""
    try:
        from game import topdown3d as _td

        cam = _td.active_cam()
        if cam is not None:
            view = _td.View(cam, cam_x + WIDTH * 0.5, cam_y + HEIGHT * 0.5)
            pt = view.screen_sim(wx, wy, h)
            if pt is not None:
                return (float(pt[0]), float(pt[1]))
    except Exception:
        pass
    return (float(wx - cam_x), float(wy - cam_y))


def _clip_ray_to_canvas(
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    margin: float = 8.0,
) -> tuple[int, int]:
    """Clip (x0, y0) -> (x1, y1) to the visible canvas without distorting ray direction."""
    min_x, max_x = margin, WIDTH - margin
    min_y, max_y = margin, HEIGHT - margin
    if min_x <= x1 <= max_x and min_y <= y1 <= max_y:
        return (int(round(x1)), int(round(y1)))
    dx = x1 - x0
    dy = y1 - y0
    t_max = 1.0
    if dx > 1e-6 and x1 > max_x:
        t_max = min(t_max, (max_x - x0) / dx)
    elif dx < -1e-6 and x1 < min_x:
        t_max = min(t_max, (min_x - x0) / dx)
    if dy > 1e-6 and y1 > max_y:
        t_max = min(t_max, (max_y - y0) / dy)
    elif dy < -1e-6 and y1 < min_y:
        t_max = min(t_max, (min_y - y0) / dy)
    t_max = max(0.0, min(1.0, t_max))
    cx = max(min_x, min(max_x, x0 + dx * t_max))
    cy = max(min_y, min(max_y, y0 + dy * t_max))
    return (int(round(cx)), int(round(cy)))


def _find_best_2d_enemy(
    px: float,
    py: float,
    desired_angle: float | None,
    *,
    max_cone_deg: float,
    max_dist: float,
    walls: list,
    prefer_id: int | None = None,
    sticky_cone_deg: float | None = None,
):
    """Find best visible alive enemy within ``max_cone_deg`` (or 360 if >= 180).

    Returns ``(enemy_id, ex, ey, ang, dist)`` or ``None``.
    """
    enemies = getattr(STATE, "enemies", None)
    if not enemies:
        return None
    full_circle = max_cone_deg >= 179.0 or desired_angle is None
    max_rad = math.radians(max_cone_deg)
    sticky_rad = math.radians(sticky_cone_deg if sticky_cone_deg is not None else max_cone_deg)
    best = None
    best_score = 1e9
    for e in enemies:
        if getattr(e, "hp", 0) <= 0:
            continue
        er = getattr(e, "rect", None)
        if er is None:
            continue
        eid = id(e)
        is_sticky = (prefer_id is not None and eid == prefer_id)
        ex, ey = float(er.centerx), float(er.centery)
        dx, dy = ex - px, ey - py
        dist = math.hypot(dx, dy)
        dist_lim = max_dist * (1.12 if is_sticky else 1.0)
        if dist < 6.0 or dist > dist_lim:
            continue
        ang = math.atan2(dy, dx)
        if full_circle:
            adiff = 0.0
        else:
            adiff = abs(_angle_diff(ang, desired_angle))
            cone = sticky_rad if is_sticky else max_rad
            if adiff > cone:
                continue
        if not _has_los(px, py, ex, ey, walls):
            continue
        # Weight angle proximity strongly when aiming, distance strongly on 360 snap.
        score = dist if full_circle else (adiff * 320.0 + dist * 0.42)
        if is_sticky:
            score *= 0.68  # hysteresis bonus prevents flickering between two targets
        if score < best_score:
            best_score = score
            best = (eid, ex, ey, ang, dist)
    return best


def is_3d_combat_active(state_name: str, *, mp_live: bool = False) -> bool:
    """True when the current gameplay state uses 3D first/third-person camera look."""
    if mp_live:
        return True
    if state_name != "GAME":
        return False
    return bool(
        getattr(STATE, "m0_3d_active", False)
        or getattr(STATE, "m6_train_active", False)
        or getattr(STATE, "m6_yard_active", False)
        or getattr(STATE, "m7_raid_active", False)
        or getattr(STATE, "m8_trap_active", False)
        or getattr(STATE, "m8_kill_active", False)
        or getattr(STATE, "m8_chase_active", False)
        or getattr(STATE, "m8_mansion_active", False)
        or getattr(STATE, "m8_flight_active", False)
        or getattr(STATE, "m8_ridge_active", False)
    )


def combat_context(state_name: str, *, mp_live: bool = False, mp_defusal: bool = False) -> dict:
    """Inspect live STATE to drive decluttered mode-aware touch buttons."""
    is_3d = is_3d_combat_active(state_name, mp_live=mp_live)
    active_m = str(getattr(STATE, "active_mission", "MISSION1") or "MISSION1")
    bottles = int(getattr(STATE, "player_bottles", 0) or 0)
    bricks = int(getattr(STATE, "_m1_bricks", 0) or 0) if active_m == "MISSION1" else 0
    has_os12 = bool(getattr(STATE, "os12_unlocked", False))
    has_k9_swap = bool(
        getattr(STATE, "k9_unlocked", False)
        and (active_m != "MISSION3" or getattr(STATE, "mission3_sidearm_acquired", False))
    )
    can_swap = is_3d or (active_m != "MISSION1" and (has_os12 or has_k9_swap))

    scene_mode = ""
    if mp_live:
        scene_mode = "mp_defusal" if mp_defusal else "mp"
    elif state_name == "WALK":
        scene_mode = "walk"
    elif state_name == "GAME":
        if getattr(STATE, "m8_flight_active", False):
            scene_mode = "m8_flight"
        elif getattr(STATE, "m8_ridge_active", False):
            scene_mode = "m8_ridge"
        elif getattr(STATE, "m8_chase_active", False):
            scene_mode = "m8_chase"
        elif getattr(STATE, "m8_kill_active", False):
            scene_mode = "m8_kill"
        elif getattr(STATE, "m6_train_active", False):
            scene_mode = "m6_train"
        elif getattr(STATE, "m6_yard_active", False) or getattr(STATE, "m0_3d_active", False):
            scene_mode = "m6_yard"
        elif getattr(STATE, "m7_raid_active", False):
            scene_mode = "m7_raid"
        elif getattr(STATE, "m8_trap_active", False) or getattr(STATE, "m8_mansion_active", False):
            scene_mode = "m8_walk3d"
        elif active_m == "MISSION7":
            m7_st = str(getattr(STATE, "mission7_stage", "") or "")
            if m7_st in ("chores", "prep"):
                scene_mode = "m7_farm"
            elif m7_st not in ("raid", "choice"):
                scene_mode = "beat"
        elif active_m == "MISSION8" and not is_3d:
            scene_mode = "beat"
        elif active_m == "MISSION2" and getattr(STATE, "mission2_stage", "") == "sniper" and getattr(STATE, "mission2_sniper3d", None) is not None:
            scene_mode = "cine_hold"

    # Lightweight proximity hint so the USE button pulses amber near doors/items.
    near_interact = False
    p = getattr(STATE, "player", None)
    if p is not None and not getattr(STATE, "player_dead", False) and not is_3d:
        px, py = float(p.rect.centerx), float(p.rect.centery)
        for d in (getattr(STATE, "doors", None) or ()):
            dr = getattr(d, "rect", None)
            if dr is not None and math.hypot(dr.centerx - px, dr.centery - py) < 92.0:
                near_interact = True
                break
        if not near_interact:
            for item in (getattr(STATE, "pickups", None) or ()):
                ir = getattr(item, "rect", None) if not isinstance(item, dict) else item.get("rect")
                if ir is not None and math.hypot(ir.centerx - px, ir.centery - py) < 86.0:
                    near_interact = True
                    break

    return {
        "is_3d": is_3d,
        "has_molotov": (
            (not is_3d)
            and state_name == "GAME"
            and active_m != "MISSION3"
            and bottles > 0
        ),
        "has_brick": (not is_3d) and state_name == "GAME" and active_m == "MISSION1" and bricks > 0,
        "can_swap_wep": state_name == "GAME" and can_swap,
        "near_interact": near_interact,
        "is_walk": state_name == "WALK",
        "scene_mode": scene_mode,
    }


def compute_2d_aim(
    overlay,
    state_name: str,
    *,
    force_360_snap: bool = False,
) -> tuple[int, int] | None:
    """Compute twin-stick 2D/2.5D aim canvas coords + sticky mobile aim assist.

    Updates ``overlay.set_aim_canvas(ax, ay)`` and the target-lock indicator.
    Projects through ``topdown3d.View.screen_sim(..., h=1.2)`` when 2.5D is
    active so crosshair, lock diamond, bullets, and molotov throws agree.
    """
    global _LAST_AIM_ANGLE, _HAS_LAST_AIM, _LOCKED_2D_ID, _LOCKED_2D_POS, _LAST_FIRE_TS

    if state_name not in ("GAME", "WALK"):
        clear_lock()
        return None
    if is_3d_combat_active(state_name):
        return None

    p = getattr(STATE, "player", None)
    if p is None or getattr(STATE, "player_dead", False):
        clear_lock()
        return None

    px, py = float(p.rect.centerx), float(p.rect.centery)
    cam_x = float(getattr(STATE, "camera_x", 0.0) or 0.0)
    cam_y = float(getattr(STATE, "camera_y", 0.0) or 0.0)
    psx, psy = _world_to_canvas_2d(px, py, cam_x, cam_y, h=1.2)

    if not _HAS_LAST_AIM:
        _LAST_AIM_ANGLE = float(getattr(p, "angle", 0.0) or 0.0)
        _HAS_LAST_AIM = True

    now = time.monotonic()
    fdx, fdy, fmag, fire_held = overlay.fire_stick_vector()
    mdx, mdy, mmag = overlay.move_stick_vector()
    assist_on = bool(getattr(SETTINGS, "aim_assist", True))
    walls = _solid_walls_2d() if assist_on else []

    if force_360_snap or fire_held:
        _LAST_FIRE_TS = now

    aim_angle = _LAST_AIM_ANGLE
    locked_target = None  # (eid, ex, ey, dist)
    strong_lock = False
    manual_drag = fmag >= _STICK_ENGAGE_MAG
    firing_or_recent = force_360_snap or fire_held or (now - _LAST_FIRE_TS) < _POST_FIRE_HOLD_S

    if manual_drag:
        # Active 360-degree twin-stick aiming (only after dragging past deadzone).
        stick_angle = math.atan2(fdy, fdx)
        aim_angle = stick_angle
        if assist_on:
            hit = _find_best_2d_enemy(
                px, py, stick_angle,
                max_cone_deg=32.0,
                max_dist=580.0,
                walls=walls,
                prefer_id=_LOCKED_2D_ID,
                sticky_cone_deg=44.0,
            )
            if hit is not None:
                eid, ex, ey, eang, dist = hit
                aim_angle = eang
                locked_target = (eid, ex, ey, dist)
                strong_lock = True
    elif firing_or_recent:
        # Tap/hold FIRE without dragging (or brief post-fire grace): sticky 360° auto-lock.
        if assist_on:
            hit = _find_best_2d_enemy(
                px, py, None,
                max_cone_deg=180.0,
                max_dist=580.0,
                walls=walls,
                prefer_id=_LOCKED_2D_ID,
            )
            if hit is not None:
                eid, ex, ey, eang, dist = hit
                aim_angle = eang
                locked_target = (eid, ex, ey, dist)
                strong_lock = bool(force_360_snap or fire_held)
        if locked_target is None and mmag >= 0.22 and not fire_held:
            aim_angle = math.atan2(mdy, mdx)
    else:
        # Walking or idle: face movement direction, or softly preview nearest enemy.
        if mmag >= 0.22:
            aim_angle = math.atan2(mdy, mdx)
        if assist_on:
            hit = _find_best_2d_enemy(
                px, py, aim_angle,
                max_cone_deg=65.0,
                max_dist=460.0,
                walls=walls,
                prefer_id=_LOCKED_2D_ID,
                sticky_cone_deg=85.0,
            )
            if hit is None:
                hit = _find_best_2d_enemy(
                    px, py, None,
                    max_cone_deg=180.0,
                    max_dist=300.0,
                    walls=walls,
                    prefer_id=_LOCKED_2D_ID,
                )
            if hit is not None:
                eid, ex, ey, eang, dist = hit
                aim_angle = eang
                locked_target = (eid, ex, ey, dist)
                strong_lock = False

    _LAST_AIM_ANGLE = aim_angle

    if locked_target is not None:
        eid, ex, ey, dist = locked_target
        lsx, lsy = _world_to_canvas_2d(ex, ey, cam_x, cam_y, h=1.2)
        ax, ay = _clip_ray_to_canvas(psx, psy, lsx, lsy)
        _LOCKED_2D_ID = eid
        _LOCKED_2D_POS = (ex, ey)
        _LOCK.update(
            active=True,
            sx=lsx,
            sy=lsy,
            strong=strong_lock,
            dist=dist,
            is_3d=False,
            ts=now,
        )
    else:
        reach = 215.0
        wx = px + math.cos(aim_angle) * reach
        wy = py + math.sin(aim_angle) * reach
        tx, ty = _world_to_canvas_2d(wx, wy, cam_x, cam_y, h=1.2)
        ax, ay = _clip_ray_to_canvas(psx, psy, tx, ty)
        _LOCKED_2D_ID = None
        _LOCKED_2D_POS = None
        _LOCK["active"] = False
        _LOCK["strong"] = False

    overlay.set_aim_canvas(ax, ay)
    return (ax, ay)


def _v_norm(v: tuple[float, float, float]) -> tuple[float, float, float]:
    n = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if n < 1e-8:
        return (0.0, 0.0, 1.0)
    return (v[0] / n, v[1] / n, v[2] / n)


def _v_cross(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _extract_3d_enemies(scene, explicit_enemies):
    if explicit_enemies is not None:
        return explicit_enemies
    for attr in ("guards", "enemies"):
        val = getattr(scene, attr, None)
        if val:
            return val
    brain = getattr(scene, "brain", None)
    if brain is not None:
        for attr in ("enemies", "guards"):
            val = getattr(brain, attr, None)
            if val:
                return val
    return None


def _extract_3d_camera(scene, camera, renderer):
    if camera is not None:
        eye, tgt, fov = camera[0], camera[1], float(camera[2])
        f = _v_norm((tgt[0] - eye[0], tgt[1] - eye[1], tgt[2] - eye[2]))
        r = _v_cross((0.0, 1.0, 0.0), f)
        if math.sqrt(r[0] * r[0] + r[1] * r[1] + r[2] * r[2]) < 1e-6:
            r = (1.0, 0.0, 0.0)
        r = _v_norm(r)
        u = _v_cross(f, r)
        return (eye, r, u, f, max(20.0, min(120.0, fov)))
    if renderer is None:
        renderer = getattr(scene, "r", None) or getattr(scene, "_r", None)
    if renderer is not None and hasattr(renderer, "cam") and hasattr(renderer, "fwd"):
        return (
            renderer.cam,
            renderer.right,
            renderer.up,
            renderer.fwd,
            float(getattr(renderer, "fov", 55.0) or 55.0),
        )
    cam_fn = getattr(scene, "camera", None)
    if callable(cam_fn):
        try:
            res = cam_fn()
            if res and len(res) >= 3:
                return _extract_3d_camera(scene, (res[0], res[1], res[2]), None)
        except Exception:
            pass
    return None


def apply_3d_aim_assist(
    scene,
    dt: float,
    *,
    enemies=None,
    camera=None,
    renderer=None,
    yaw_sign: float = 1.0,
    pitch_sign: float = 1.0,
    yaw_clamp: tuple[float, float] | None = None,
    pitch_clamp: tuple[float, float] = (-45.0, 45.0),
) -> bool:
    """Smooth magnetic 3D aim assist + sticky target-lock indicator for mobile.

    Uses exact camera-space angular deltas (``atan2(cam_x, cam_z)`` and
    ``atan2(cam_y, cam_z)``) from the live camera basis so yaw/pitch pulls always
    converge accurately toward the enemy chest without FOV distortion or drift.
    """
    global _LOCKED_3D_ID

    if not getattr(SETTINGS, "aim_assist", True):
        if _LOCK.get("is_3d"):
            clear_lock()
        return False
    if getattr(scene, "dying", False):
        if _LOCK.get("is_3d"):
            clear_lock()
        return False

    elist = _extract_3d_enemies(scene, enemies)
    if not elist:
        if _LOCK.get("is_3d"):
            clear_lock()
        return False

    cam_basis = _extract_3d_camera(scene, camera, renderer)
    if cam_basis is None:
        if _LOCK.get("is_3d"):
            clear_lock()
        return False

    eye, right, up, fwd, fov = cam_basis
    focal_w = (WIDTH * 0.5) / max(1e-4, math.tan(math.radians(fov) * 0.5))

    acquire_deg = 12.5
    keep_deg = 16.5
    best = None
    best_score = 1e9

    for e in elist:
        if isinstance(e, dict):
            if not e.get("alive", True) or float(e.get("hp", 1.0)) <= 0.0:
                continue
            if "active" in e and not e.get("active"):
                continue
            if e.get("dead") or e.get("dying"):
                continue
            pos = e.get("pos")
            if pos is None and "x" in e and "z" in e:
                pos = (float(e["x"]), float(e.get("y", 0.0)), float(e["z"]))
        else:
            if not getattr(e, "alive", True) or float(getattr(e, "hp", 1.0)) <= 0.0:
                continue
            if hasattr(e, "active") and not getattr(e, "active"):
                continue
            pos = getattr(e, "pos", None)
            if pos is None and hasattr(e, "x") and hasattr(e, "z"):
                pos = (float(getattr(e, "x")), float(getattr(e, "y", 0.0)), float(getattr(e, "z")))
        if pos is None:
            continue

        dx = float(pos[0]) - eye[0]
        dy = (float(pos[1]) + 1.18) - eye[1]
        dz = float(pos[2]) - eye[2]
        cz = dx * fwd[0] + dy * fwd[1] + dz * fwd[2]
        if cz < 1.2 or cz > 95.0:
            continue
        cx_cam = dx * right[0] + dy * right[1] + dz * right[2]
        cy_cam = dx * up[0] + dy * up[1] + dz * up[2]

        dx_deg = math.degrees(math.atan2(cx_cam, cz))
        dy_deg = math.degrees(math.atan2(cy_cam, cz))
        ang_dist = math.hypot(dx_deg, dy_deg)

        eid = id(e)
        is_sticky = (_LOCKED_3D_ID is not None and eid == _LOCKED_3D_ID)
        cone = keep_deg if is_sticky else acquire_deg
        if ang_dist > cone:
            continue

        score = ang_dist * (0.72 if is_sticky else 1.0)
        if score < best_score:
            best_score = score
            sx = WIDTH * 0.5 + (cx_cam / cz) * focal_w
            sy = HEIGHT * 0.5 - (cy_cam / cz) * focal_w
            best = (eid, sx, sy, cz, dx_deg, dy_deg)

    if best is None:
        if _LOCK.get("is_3d"):
            clear_lock()
        return False

    eid, sx, sy, cz, dx_deg, dy_deg = best
    _LOCKED_3D_ID = eid
    engaged = bool(getattr(scene, "firing", False) or getattr(scene, "aiming", False))
    _LOCK.update(
        active=True,
        sx=sx,
        sy=sy,
        strong=engaged,
        dist=cz,
        is_3d=True,
        ts=time.monotonic(),
    )

    # Smooth proportional pull toward enemy chest (stronger when firing or ADS).
    step_dt = max(0.0, min(0.05, float(dt)))
    rate = 8.5 if engaged else 2.6
    pull = min(0.38, rate * step_dt)

    if hasattr(scene, "yaw"):
        ny = float(scene.yaw) + dx_deg * pull * yaw_sign
        if yaw_clamp is not None:
            ny = max(yaw_clamp[0], min(yaw_clamp[1], ny))
        else:
            ny = ny % 360.0
        scene.yaw = ny
    if hasattr(scene, "pitch"):
        np_val = float(scene.pitch) + dy_deg * pull * pitch_sign
        scene.pitch = max(pitch_clamp[0], min(pitch_clamp[1], np_val))
    return True


def is_3d_target_under_reticle() -> bool:
    """True if a 3D enemy is currently inside the mobile aim-assist lock cone."""
    return bool(_LOCK.get("active") and _LOCK.get("is_3d"))


def draw_lock_indicator(surface: pygame.Surface) -> None:
    """Draw crisp ZARYA-86 amber target-lock diamond over the assisted enemy."""
    if not _LOCK.get("active") or not getattr(SETTINGS, "aim_assist", True):
        return
    sx = int(round(_LOCK["sx"]))
    sy = int(round(_LOCK["sy"]))
    if sx < -24 or sx > WIDTH + 24 or sy < -24 or sy > HEIGHT + 24:
        return
    strong = bool(_LOCK.get("strong"))
    pulse = 0.5 + 0.5 * math.sin(time.monotonic() * (11.0 if strong else 5.5))
    r = int(round((15 if strong else 18) + pulse * 2.5))
    col = (255, 198, 72) if strong else (218, 168, 76)
    sh = (12, 10, 8)
    pts = ((sx, sy - r), (sx + r, sy), (sx, sy + r), (sx - r, sy))
    sh_pts = ((sx + 1, sy - r + 1), (sx + r + 1, sy + 1), (sx + 1, sy + r + 1), (sx - r + 1, sy + 1))
    pygame.draw.polygon(surface, sh, sh_pts, 2)
    pygame.draw.polygon(surface, col, pts, 2 if strong else 1)
    # Four tiny inner ticks on active lock for instant readability on bright snow/concrete.
    if strong:
        t0, t1 = max(3, r - 6), r - 2
        for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
            pygame.draw.line(
                surface, (255, 236, 178),
                (sx + dx * t0, sy + dy * t0),
                (sx + dx * t1, sy + dy * t1), 2,
            )
