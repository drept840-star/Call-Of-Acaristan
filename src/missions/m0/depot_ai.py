"""depot_ai.py - Survival-horror Guard stealth AI & un-killable Witness stalker.

Guards are sparse, tense, and lethal: tight sight cones against a crouching,
flashlight-OFF player, active noise/corpse investigation, and panicked torch
sweeping during the blackout.

The **Witness** is an un-killable, repellable survival-horror stalker:
  * Pre-blackout ``GLIMPSE`` sighting at the end of the NW Archive Stacks that
    tilts its head and slips back into darkness when stared at, lit, or
    approached within ~8.5 m.
  * Post-blackout lifecycle: ``STALK`` (stealth-respecting pursuit with eerie
    dead-still ``listen`` pauses) -> ``ENRAGED`` (0.45 s windup telegraph ->
    sprint burst -> recovery window) -> ``LUNGE`` (0.22 s telegraphed strike
    with recovery cooldown) -> ``STAGGER`` (knockback opening) -> ``RETREAT``
    (repelled when damage hits ``repel_hp``, disappears ``hidden=True`` for
    7-10.5 s, then re-emerges from an unseen flank with a slight speed edge).
  * Always remains ``alive = True`` so the dread never switches off before
    extraction at the East Loading Shutter.
"""
from __future__ import annotations

import json
import math
import os

from engine3d import clamp

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "enemy_types.json"), encoding="utf-8") as _fh:
    _ENEMY_TYPES = json.load(_fh).get("enemy_types", {})

# Walkable shadow anchors (tx, ty) verified clear of walls & prop boxes in
# mission0.depot.level.json / depot_world.py.
_GLIMPSE_TILE = (2, 1)
_SHADOW_ANCHORS = (
    (1, 1),
    (2, 1),
    (5, 1),
    (6, 2),
    (8, 1),
    (12, 1),
    (13, 3),
    (8, 7),
    (11, 7),
    (1, 5),
    (5, 5),
    (1, 8),
    (2, 8),
)
_BLACKOUT_FLANK_TILES = ((6, 2), (5, 1), (2, 1), (8, 7), (12, 1), (1, 5))

# Tuning constants
_WITNESS_REPEL_MIN = 120
_WITNESS_REPEL_MAX = 160
_WITNESS_STAGGER_S = 0.85
_WITNESS_STAGGER_ACCUM = 72.0
_WITNESS_ENRAGE_WINDUP_S = 0.45
_WITNESS_ENRAGE_CHARGE_S = 3.20
_WITNESS_ENRAGE_RECOVER_S = 1.25
_WITNESS_ENRAGE_CD_S = 4.50
_WITNESS_BEAM_RANGE_M = 9.5
_WITNESS_BEAM_RAGE_S = 0.72
_WITNESS_CLOSE_RAGE_M = 4.6
_WITNESS_CLOSE_RAGE_S = 1.30
_WITNESS_LUNGE_RANGE_M = 2.45
_WITNESS_LUNGE_WINDUP_S = 0.22
_WITNESS_LUNGE_TOTAL_S = 0.72
_WITNESS_LUNGE_HIT_M = 2.95
_WITNESS_LUNGE_CD_S = 2.10
_WITNESS_STEALTH_DETECT_M = 3.2
_WITNESS_FLEE_MAX_S = 1.35
_WITNESS_GLIMPSE_DIST_M = 8.5
_WITNESS_GLIMPSE_SLIP_S = 0.30
_WITNESS_GLIMPSE_STARE_S = 0.35


def _wrap(deg):
    return (deg + 180.0) % 360.0 - 180.0


def _yaw_to(ax, az, bx, bz):
    return math.degrees(math.atan2(bx - ax, bz - az)) % 360.0


def _dir_of(yaw):
    r = math.radians(yaw)
    return math.sin(r), math.cos(r)


def _turn_toward(cur, tgt, max_deg):
    d = _wrap(tgt - cur)
    if abs(d) <= max_deg:
        return tgt % 360.0
    return (cur + math.copysign(max_deg, d)) % 360.0


def _emit(scene, kind, actor, pos=None):
    buf = getattr(scene, "_ai_events", None)
    if buf is None:
        return
    try:
        buf.append((kind, actor, pos if pos is not None else actor["pos"]))
    except Exception:
        pass


def _tile_fn(world=None):
    if world is not None and hasattr(world, "tile_center"):
        return world.tile_center
    from .depot_world import tile_center
    return tile_center


def _look_fwd_xz(scene):
    fn = getattr(scene, "look_fwd", None)
    if callable(fn):
        try:
            vec = fn()
            if len(vec) >= 3:
                return float(vec[0]), float(vec[2])
            if len(vec) == 2:
                return float(vec[0]), float(vec[1])
        except Exception:
            pass
    yaw = float(getattr(scene, "yaw", 0.0))
    return _dir_of(yaw)


def _in_player_beam(scene, world, gx, gy, gz, dist, *, max_dist=16.0, min_dot=0.88):
    if not bool(getattr(scene, "flashlight_on", False)) or dist >= max_dist:
        return False
    px, py, pz = getattr(scene, "pos", (0.0, 0.0, 0.0))
    fx, fz = _look_fwd_xz(scene)
    fl = math.hypot(fx, fz) or 1.0
    fx, fz = fx / fl, fz / fl
    vx, vz = (gx - px) / max(0.01, dist), (gz - pz) / max(0.01, dist)
    if fx * vx + fz * vz <= min_dot:
        return False
    eye_y = py + (1.05 if bool(getattr(scene, "crouching", False)) else 1.48)
    return not world.segment_blocked((px, eye_y, pz), (gx, gy + 1.35, gz), slack=0.25)


def _pick_shadow_anchor(origin_xz, *, world=None, look_fwd=None, min_dist=10.0,
                        prefer_far=False, prefer_behind=False, prefer_unseen=False,
                        candidates=None, max_sweet=17.5):
    p = _tile_fn(world)
    ox, oz = origin_xz
    tiles = candidates if candidates is not None else _SHADOW_ANCHORS
    lfx, lfz = (0.0, 1.0)
    if look_fwd is not None:
        raw_x = float(look_fwd[0])
        raw_z = float(look_fwd[2] if len(look_fwd) >= 3 else look_fwd[1])
        ln = math.hypot(raw_x, raw_z) or 1.0
        lfx, lfz = raw_x / ln, raw_z / ln

    best_pos = None
    best_score = -1e9
    fallback_pos = None
    fallback_d = -1.0

    for tx, ty in tiles:
        pos = p(tx, ty)
        ax, _ay, az = pos
        d = math.hypot(ax - ox, az - oz)
        if d > fallback_d:
            fallback_d = d
            fallback_pos = pos
        if d < min_dist:
            continue
        score = d * 1.0 if prefer_far else -abs(d - 13.5) * 0.65 + min(d, max_sweet) * 0.35
        if prefer_behind and look_fwd is not None:
            vx, vz = (ax - ox) / max(0.01, d), (az - oz) / max(0.01, d)
            # Negative dot = behind player's view direction
            score += -(lfx * vx + lfz * vz) * 8.0
        if prefer_unseen and world is not None:
            try:
                if world.segment_blocked((ox, 1.42, oz), (ax, 1.40, az), slack=0.22):
                    score += 12.0
            except Exception:
                pass
        if score > best_score:
            best_score = score
            best_pos = pos

    return best_pos if best_pos is not None else (fallback_pos or p(2, 1))


def guard_spheres(g):
    """Standing/crouched hit spheres ``[(dy, radius, is_head, zone), ...]``."""
    if g.get("hidden") or g.get("state") == "VANISHED":
        return ()
    if g.get("kind") == "witness":
        return (
            (1.18, 0.42, False, "chest"),
            (1.70, 0.24, True, "head"),
            (0.74, 0.34, False, "gut"),
            (0.32, 0.30, False, "leg"),
        )
    crouch = g.get("stance") == "crouch"
    if crouch:
        return (
            (0.86, 0.42, False, "chest"),
            (1.26, 0.24, True, "head"),
            (0.42, 0.34, False, "leg"),
        )
    return (
        (1.14, 0.44, False, "chest"),
        (1.64, 0.24, True, "head"),
        (0.72, 0.34, False, "gut"),
        (0.30, 0.30, False, "leg"),
    )


def make_actor(slot, kind, pos, waypoints, *, alerted=False, torch=True,
               glimpse=False, panicked=False):
    spec = _ENEMY_TYPES.get(kind, _ENEMY_TYPES.get("sentinel", {}))
    raw_hp = int(spec.get("hp", 140 if kind == "witness" else 95))
    is_w = kind == "witness"
    repel_base = int(clamp(raw_hp, _WITNESS_REPEL_MIN, _WITNESS_REPEL_MAX)) if is_w else raw_hp
    hp = repel_base if is_w else raw_hp
    speed = float(spec.get("speed", 3.4 if is_w else 2.5))
    sight_mul = float(spec.get("sight_mul", 1.0))
    dmg = int(spec.get("dmg", 28 if is_w else 12))
    rig_variant = {
        "sentinel": "rifle",
        "charger": "rusher",
        "officer": "officer",
        "heavy": "heavy",
        "witness": "witness",
    }.get(kind, "rifle")
    x, y, z = pos
    yaw0 = 180.0
    if len(waypoints) >= 2:
        yaw0 = _yaw_to(x, z, waypoints[1][0], waypoints[1][1])
    if is_w and glimpse:
        state0 = "GLIMPSE"
        stance0 = "glimpse"
        alerted0 = False
    elif is_w:
        state0 = "STALK"
        stance0 = "stalk"
        alerted0 = bool(alerted)
    else:
        state0 = "ALERT" if alerted else "PATROL"
        stance0 = "stand"
        alerted0 = bool(alerted)

    return {
        "slot": int(slot),
        "kind": kind,
        "rig_variant": rig_variant,
        "pos": (float(x), float(y), float(z)),
        "yaw": yaw0,
        "hp": hp,
        "max_hp": hp,
        "speed": speed,
        "sight_mul": sight_mul,
        "dmg": dmg,
        "alive": True,
        "hidden": False,
        "glimpse": bool(is_w and glimpse),
        "panicked": bool(panicked and not is_w),
        "panic_t": -9.0,
        "panic_emitted": False,
        "torch_jitter": 0.0,
        "dead_t": -9.0,
        "fall": None,
        "mags": 2 if kind in ("heavy", "officer") else (0 if is_w else 1),
        "waypoints": tuple((float(wx), float(wz)) for wx, wz in waypoints),
        "wp_idx": 0,
        "wait_t": 0.0,
        "state": state0,
        "awareness": 1.0 if alerted0 else 0.0,
        "alerted": alerted0,
        "torch": bool(torch and not is_w),
        "investigate_pos": None,
        "last_seen_pos": None,
        "last_seen_t": -9.0,
        "search_until": -9.0,
        "moving": False,
        "stance": stance0,
        "pose": None,
        "pose_t": 0.0,
        "next_burst": (1.45 if panicked else 1.0) + 0.35 * (slot % 4),
        "burst_left": 0,
        "burst_next": 0.0,
        "last_shot_t": -9.0,
        "shot_dir": None,
        "hit_t": -9.0,
        "hit_dir": None,
        "stagger_t": -9.0,
        "stagger_until": -9.0,
        "stagger_accum": 0.0,
        "flinch_t": -9.0,
        "knock_vel": (0.0, 0.0),
        "lunge_t": -9.0,
        "lunge_cd": 0.0,
        "lunge_strike_at": -9.0,
        "lunge_end_at": -9.0,
        "lunge_hit_done": True,
        "down_t": -9.0,
        "up_at": -9.0,
        "down_until": -9.0,
        "fall_from": None,
        "punch_t": -9.0,
        "shove": None,
        "gphase": float(slot) * 1.37,
        # Witness repellable stalker lifecycle
        "repel_base_hp": repel_base if is_w else hp,
        "repel_max_hp": repel_base if is_w else hp,
        "repel_hp": repel_base if is_w else hp,
        "repel_dmg": 0.0,
        "repel_count": 0,
        "banished_until": -9.0,
        "retreat_target": None,
        "retreat_from_xz": None,
        "retreat_phase": "",
        "retreat_flee_until": -9.0,
        "enrage_phase": "",
        "enrage_t": -9.0,
        "enrage_until": -9.0,
        "enrage_cd_until": -9.0,
        "pending_enrage": False,
        "beam_rage_t": 0.0,
        "close_rage_t": 0.0,
        "listen_t": 0.0,
        "listen_cd": 3.5,
        "patrol_anchor_idx": 0,
        "glimpse_watch_t": 0.0,
        "glimpse_slip_t": -9.0,
        "glimpse_triggered": False,
        "aggression": 1.0,
        "speed_edge": 1.0,
        "_in_beam": False,
        "_banish_emit_due": False,
        "_vanish_emit_due": False,
        "_taken_emitted": False,
        "_body_found": False,
    }


def spawn_shadow_glimpse(pos=None, slot=9, *, world=None):
    """Build the pre-blackout NW Archive Stacks Witness sighting actor."""
    p = _tile_fn(world)
    gpos = pos if pos is not None else p(*_GLIMPSE_TILE)
    gl = make_actor(slot, "witness", gpos, ((gpos[0], gpos[2]),),
                    alerted=False, torch=False, glimpse=True)
    # Face south down the Archive Stacks aisle toward the approaching player.
    gl["yaw"] = 180.0
    return gl


def initial_roster(world, *, include_glimpse=True):
    """Build sparse survival-horror roster: 2 tense Guards + NW shadow glimpse."""
    p = _tile_fn(world)
    # 1. SW / Archive hallway sentinel (stays clear of Security Desk at (5.55, 7.85))
    s1 = p(5, 5)
    g1 = make_actor(
        0, "sentinel", s1,
        ((s1[0], s1[2]), (p(2, 5)[0], p(2, 5)[2]), (p(5, 6)[0], p(5, 6)[2])),
        torch=True,
    )
    # 2. Vault 114 officer watching Manifest 114
    s2 = p(12, 3)
    g2 = make_actor(
        1, "officer", s2,
        ((s2[0], s2[2]), (p(9, 1)[0], p(9, 1)[2]), (p(12, 1)[0], p(12, 1)[2])),
        torch=True,
    )
    roster = [g1, g2]
    if include_glimpse:
        roster.append(spawn_shadow_glimpse(p(*_GLIMPSE_TILE), slot=9, world=world))
    return roster


def spawn_blackout_wave(player_pos, next_slot=10, *, world=None, look_fwd=None,
                        now_t=None):
    """Spawn the blackout Witness on a dark flank (>8.5 m) + 1 panicked Bay Guard."""
    p = _tile_fn(world)
    px, _py, pz = player_pos
    wpos = _pick_shadow_anchor(
        (px, pz),
        world=world,
        look_fwd=look_fwd,
        min_dist=8.5,
        prefer_far=False,
        prefer_behind=look_fwd is not None,
        prefer_unseen=world is not None,
        candidates=_BLACKOUT_FLANK_TILES,
        max_sweet=18.0,
    )
    witness = make_actor(next_slot, "witness", wpos, ((wpos[0], wpos[2]),),
                         alerted=True, torch=False, glimpse=False)
    witness["yaw"] = _yaw_to(wpos[0], wpos[2], px, pz)
    witness["last_seen_pos"] = (float(px), float(pz))
    witness["last_seen_t"] = float(now_t) if now_t is not None else -9.0
    witness["_init_seen_t"] = now_t is None
    witness["retreat_from_xz"] = (float(px), float(pz))

    # One panicked Guard near the East Loading Bay (south of the parked van)
    gp = p(11, 7)
    bay_guard = make_actor(
        next_slot + 1, "sentinel", gp,
        ((gp[0], gp[2]), (p(9, 7)[0], p(9, 7)[2]), (p(12, 8)[0], p(12, 8)[2])),
        alerted=False, torch=True, panicked=True,
    )
    bay_guard["state"] = "SEARCH"
    bay_guard["awareness"] = 0.45
    bay_guard["investigate_pos"] = (float(px), float(pz))
    bay_guard["yaw"] = _yaw_to(gp[0], gp[2], px, pz)
    return [witness, bay_guard]


def apply_witness_damage(g, dmg, now_t, *, heavy=False, source_xz=None):
    """Apply non-lethal repel damage to The Witness.

    Returns ``"flinch"``, ``"stagger"``, or ``"banish"``. Never sets
    ``alive = False``; hitting ``repel_hp <= 0`` sends it into ``RETREAT``
    where it vanishes (``hidden = True``) and re-emerges from an unseen flank.
    """
    if g is None or g.get("kind") != "witness":
        return "flinch"
    g["alive"] = True
    now = float(now_t)
    d = max(0.0, float(dmg))
    gx, _gy, gz = g["pos"]

    if source_xz is not None:
        sx, sz = float(source_xz[0]), float(source_xz[1])
        dx, dz = gx - sx, gz - sz
        ln = math.hypot(dx, dz) or 1.0
        ux, uz = dx / ln, dz / ln
        g["hit_dir"] = (ux, uz)
        g["retreat_from_xz"] = (sx, sz)
        g["last_seen_pos"] = (sx, sz)
        g["last_seen_t"] = now
    else:
        ux, uz = g.get("hit_dir") or (0.0, -1.0)

    g["hit_t"] = now

    # Pre-blackout shadow glimpse vanishes instantly when shot.
    if g.get("glimpse"):
        if not g.get("hidden") and g.get("state") != "VANISHED":
            g["glimpse_triggered"] = True
            g["state"] = "VANISHED"
            g["stance"] = "hidden"
            g["hidden"] = True
            g["moving"] = False
            g["_vanish_emit_due"] = True
            return "banish"
        return "flinch"

    # Already retreating or vanished — absorb extra pellets cleanly.
    if g.get("hidden") or g.get("state") in ("RETREAT", "VANISHED"):
        return "flinch"

    repel_max = int(max(1, g.get("repel_max_hp", _WITNESS_REPEL_MAX)))
    g["repel_dmg"] = float(g.get("repel_dmg", 0.0)) + d
    rem = max(0.0, float(repel_max) - g["repel_dmg"])
    g["repel_hp"] = int(math.ceil(rem))
    # Keep legacy ``hp`` strictly positive so nothing marks Witness dead.
    g["hp"] = max(1, g["repel_hp"])
    g["max_hp"] = repel_max

    if rem <= 0.0:
        count = int(g.get("repel_count", 0)) + 1
        g["repel_count"] = count
        base = int(g.get("repel_base_hp", repel_max))
        next_max = int(round(base * (1.0 + 0.16 * min(4, count))))
        g["repel_max_hp"] = next_max
        g["repel_hp"] = next_max
        g["repel_dmg"] = 0.0
        g["hp"] = next_max
        g["max_hp"] = next_max
        g["state"] = "RETREAT"
        g["stance"] = "retreat"
        g["retreat_phase"] = "flee"
        g["retreat_flee_until"] = now + _WITNESS_FLEE_MAX_S
        vanish_s = max(7.2, 10.5 - 0.8 * (count - 1))
        g["banished_until"] = now + vanish_s
        g["retreat_target"] = None
        g["hidden"] = False
        g["moving"] = True
        g["enrage_phase"] = ""
        g["pending_enrage"] = False
        g["beam_rage_t"] = 0.0
        g["close_rage_t"] = 0.0
        g["lunge_hit_done"] = True
        g["listen_t"] = 0.0
        g["stagger_accum"] = 0.0
        g["knock_vel"] = (ux * 3.8, uz * 3.8)
        g["aggression"] = min(1.35, 1.0 + 0.08 * count)
        g["speed_edge"] = 1.0 + 0.05 * min(5, count)
        g["_banish_emit_due"] = True
        return "banish"

    g["stagger_accum"] = float(g.get("stagger_accum", 0.0)) + d
    if heavy or d >= 38.0 or g["stagger_accum"] >= _WITNESS_STAGGER_ACCUM:
        g["stagger_accum"] = 0.0
        g["stagger_t"] = now
        g["stagger_until"] = now + _WITNESS_STAGGER_S
        g["state"] = "STAGGER"
        g["stance"] = "stagger"
        g["moving"] = False
        g["enrage_phase"] = ""
        g["lunge_hit_done"] = True
        g["lunge_cd"] = max(float(g.get("lunge_cd", 0.0)), 0.50)
        g["listen_t"] = 0.0
        g["knock_vel"] = (ux * (3.2 if heavy else 2.2), uz * (3.2 if heavy else 2.2))
        return "stagger"

    g["flinch_t"] = now
    return "flinch"


def notify_noise(actors, origin_xz, radius, now_t, *, lethal_loud=False):
    """Propagate gunfire / footsteps / Molotov blasts to living Guards & Witness."""
    ox, oz = float(origin_xz[0]), float(origin_xz[1])
    for g in actors:
        if not g["alive"] or g.get("hidden"):
            continue
        gx, _gy, gz = g["pos"]
        d = math.hypot(gx - ox, gz - oz)
        if d > radius:
            continue
        if g["kind"] == "witness":
            if g.get("glimpse") or g.get("state") in ("VANISHED", "RETREAT"):
                continue
            g["last_seen_pos"] = (ox, oz)
            g["last_seen_t"] = now_t
            g["listen_t"] = 0.0
            if lethal_loud and d <= min(20.0, radius * 0.9) and now_t >= g.get("enrage_cd_until", -9.0):
                g["pending_enrage"] = True
            continue
        if lethal_loud or d < radius * 0.45:
            g["awareness"] = 1.0
            g["alerted"] = True
            g["state"] = "ALERT"
            g["last_seen_pos"] = (ox, oz)
            g["last_seen_t"] = now_t
            g["search_until"] = now_t + 7.5
            g["investigate_pos"] = (ox, oz)
            if g.get("panicked"):
                g["panic_t"] = now_t
        else:
            gain = 0.52 * (1.0 - d / max(1.0, radius))
            g["awareness"] = clamp(g["awareness"] + gain, 0.0, 1.0)
            g["investigate_pos"] = (ox, oz)
            if g["awareness"] >= 0.98:
                g["alerted"] = True
                g["state"] = "ALERT"
                g["search_until"] = now_t + 6.5
            elif g["state"] == "PATROL":
                g["state"] = "SEARCH"


def _step_toward(g, world, tgt_xz, speed, dt, *, turn_rate=320.0):
    gx, gy, gz = g["pos"]
    dx, dz = tgt_xz[0] - gx, tgt_xz[1] - gz
    dist = math.hypot(dx, dz)
    if dist < 0.20:
        g["moving"] = False
        return True
    wp = world.bfs_next_waypoint((gx, gz), tgt_xz) if world.segment_blocked(
        (gx, 0.9, gz), (tgt_xz[0], 0.9, tgt_xz[1]), slack=0.35
    ) else tgt_xz
    wdx, wdz = wp[0] - gx, wp[1] - gz
    wd = math.hypot(wdx, wdz) or 1.0
    vx, vz = (wdx / wd) * speed, (wdz / wd) * speed
    nx, nz = world.move_capsule(gx, gz, vx * dt, vz * dt, r=0.34)
    moved = math.hypot(nx - gx, nz - gz)
    g["pos"] = (nx, gy, nz)
    g["moving"] = moved > 0.004
    if g["moving"]:
        g["yaw"] = _turn_toward(g["yaw"], _yaw_to(gx, gz, nx, nz), turn_rate * dt)
        g["gphase"] += (moved / max(0.9, 0.72 + 0.25 * speed)) * math.tau
    return dist < 0.45


def _apply_knock(g, world, dt):
    kx, kz = g.get("knock_vel") or (0.0, 0.0)
    if abs(kx) < 0.04 and abs(kz) < 0.04:
        g["knock_vel"] = (0.0, 0.0)
        return
    gx, gy, gz = g["pos"]
    nx, nz = world.move_capsule(gx, gz, kx * dt, kz * dt, r=0.34)
    g["pos"] = (nx, gy, nz)
    decay = math.exp(-dt * 7.5)
    g["knock_vel"] = (kx * decay, kz * decay)


def update_actors(scene, world, dt):
    """Step every Guard and The Witness; returns ``(max_awareness, witness_dist)``."""
    now = float(getattr(scene, "t", 0.0))
    px, py, pz = getattr(scene, "pos", (0.0, 0.0, 0.0))
    crouching = bool(getattr(scene, "crouching", False))
    flashlight_on = bool(getattr(scene, "flashlight_on", False))
    twist = bool(getattr(scene, "twist", False))
    guards = getattr(scene, "guards", ())
    on_guard_alert = getattr(scene, "on_guard_alert", None)
    on_guard_shot = getattr(scene, "on_guard_shot", None)

    p_eye = (px, py + (1.05 if crouching else 1.48), pz)
    p_chest = (px, py + (0.85 if crouching else 1.24), pz)
    max_aw = 0.0
    witness_dist = 999.0

    for g in guards:
        if not g["alive"]:
            if g["kind"] != "witness" and not g.get("_taken_emitted"):
                g["_taken_emitted"] = True
                _emit(scene, "guard_taken", g)
            continue

        gx, gy, gz = g["pos"]
        dist = math.hypot(px - gx, pz - gz)
        if g["kind"] == "witness":
            wd = _update_witness(scene, world, g, dt, dist)
            if wd is not None:
                witness_dist = min(witness_dist, wd)
            continue

        if now < g.get("down_until", -9.0):
            g["moving"] = False
            g["torch_jitter"] = 0.0
            continue

        if g.get("panicked") and not g.get("panic_emitted"):
            g["panic_emitted"] = True
            g["panic_t"] = now
            _emit(scene, "guard_panic", g)

        # Sight check: tight stealth cone against crouching flashlight-OFF player
        g_eye = (gx, gy + 1.52, gz)
        fx, fz = _dir_of(g["yaw"])
        to_x, to_z = (px - gx) / max(0.01, dist), (pz - gz) / max(0.01, dist)
        dot = fx * to_x + fz * to_z

        if flashlight_on:
            sight_range = 18.0 * g["sight_mul"] * (0.82 if twist else 1.0)
            in_cone = (dot > 0.25) or (dist < 4.2)
        elif crouching:
            # Dark crouched player is invisible beyond ~3.0 m unless right in front
            sight_range = min(3.15, 3.0 * g["sight_mul"]) * (0.85 if twist else 1.0)
            in_cone = (dot > 0.35) or (dist < 1.9)
        else:
            sight_range = 9.0 * g["sight_mul"] * (0.76 if twist else 1.0)
            in_cone = (dot > 0.45) or (dist < 2.6)

        can_see = (dist <= sight_range and in_cone
                   and not world.segment_blocked(g_eye, p_eye, slack=0.22))

        if can_see:
            g["last_seen_pos"] = (px, pz)
            g["last_seen_t"] = now
            g["investigate_pos"] = (px, pz)
            g["search_until"] = now + 6.5
            if flashlight_on:
                rate = 1.85 if dist < 9.0 else 1.05
            elif crouching:
                rate = 1.25 if dist < 1.9 else 0.55
            else:
                rate = 1.15 if dist < 5.0 else 0.72
            g["awareness"] = clamp(g["awareness"] + rate * dt, 0.0, 1.0)
            if g["awareness"] >= 0.99:
                if not g["alerted"]:
                    g["alerted"] = True
                    if g.get("panicked"):
                        g["panic_t"] = now
                        _emit(scene, "guard_panic", g)
                    if callable(on_guard_alert):
                        on_guard_alert(g)
                g["state"] = "ALERT"
            elif g["awareness"] >= 0.35 and g["state"] == "PATROL":
                g["state"] = "SEARCH"
        else:
            # Spot a fallen colleague -> investigate & panic during blackout
            for other in guards:
                if other["alive"] or other["kind"] == "witness" or other.get("_body_found"):
                    continue
                ox, oy, oz = other["pos"]
                bd = math.hypot(ox - gx, oz - gz)
                if bd < 7.5 and not world.segment_blocked(g_eye, (ox, oy + 0.35, oz), slack=0.25):
                    other["_body_found"] = True
                    g["awareness"] = clamp(g["awareness"] + 0.65, 0.0, 1.0)
                    g["investigate_pos"] = (ox, oz)
                    if g["state"] == "PATROL":
                        g["state"] = "SEARCH"
                    if twist and not g.get("panicked"):
                        g["panicked"] = True
                        g["panic_t"] = now
                        _emit(scene, "guard_panic", g)
            if g["state"] == "ALERT" and now > g.get("search_until", -9.0):
                g["state"] = "SEARCH"
                g["alerted"] = False
                g["investigate_pos"] = g.get("last_seen_pos")
            if g["state"] != "ALERT":
                g["awareness"] = max(0.0, g["awareness"] - 0.16 * dt)
                if g["awareness"] <= 0.02 and g["state"] == "SEARCH" and g["investigate_pos"] is None:
                    g["state"] = "PATROL"

        max_aw = max(max_aw, g["awareness"])

        # Jittery torch angle for panicked guard
        if g.get("panicked"):
            g["torch_jitter"] = (
                math.sin(now * 6.3 + g["slot"]) * 24.0
                + math.sin(now * 14.1 + g["slot"] * 2.3) * 9.0
            )
        else:
            g["torch_jitter"] = 0.0

        # State movement & firing
        if g["state"] == "PATROL":
            g["stance"] = "stand"
            wps = g["waypoints"]
            if len(wps) >= 2:
                if g["wait_t"] > 0.0:
                    g["wait_t"] -= dt
                    g["moving"] = False
                else:
                    tgt = wps[g["wp_idx"] % len(wps)]
                    if _step_toward(g, world, tgt, g["speed"] * 0.54, dt):
                        g["wp_idx"] = (g["wp_idx"] + 1) % len(wps)
                        g["wait_t"] = 1.9
            else:
                g["moving"] = False
        elif g["state"] == "SEARCH":
            g["stance"] = "stand"
            inv = g.get("investigate_pos")
            if inv is not None:
                spd_mul = 0.68 if g.get("panicked") else 0.78
                if _step_toward(g, world, inv, g["speed"] * spd_mul, dt):
                    g["investigate_pos"] = None
                    g["wait_t"] = 2.4
            else:
                g["moving"] = False
                if g.get("panicked"):
                    sweep = math.sin(now * 4.4 + g["slot"]) * 95.0 + math.sin(now * 11.7) * 32.0
                else:
                    sweep = math.sin(now * 2.2 + g["slot"]) * 48.0
                g["yaw"] = (g["yaw"] + sweep * dt) % 360.0
        else:
            # ALERT combat: punchy, lethal, sparse (panicked guard fires erratically)
            if can_see:
                aim_yaw = _yaw_to(gx, gz, px, pz)
                turn = 290.0 if g.get("panicked") else 420.0
                g["yaw"] = _turn_toward(g["yaw"], aim_yaw, turn * dt)
                want_dist = 4.5 if g["kind"] == "charger" else (9.0 if g["kind"] == "heavy" else 7.2)
                if g.get("panicked") and dist < 5.5:
                    g["moving"] = False
                    g["stance"] = "stand"
                elif dist > want_dist:
                    _step_toward(g, world, (px, pz), g["speed"] * (0.85 if g.get("panicked") else 1.0), dt)
                    g["stance"] = "stand"
                else:
                    g["moving"] = False
                    g["stance"] = "crouch" if (g["kind"] in ("sentinel", "officer") and dist > 4.2 and not g.get("panicked")) else "stand"
                if now >= g["next_burst"] and g["burst_left"] <= 0:
                    if g.get("panicked"):
                        g["burst_left"] = 1 if (int(now * 3) + g["slot"]) % 2 == 0 else 2
                    elif g["kind"] == "heavy":
                        g["burst_left"] = 3
                    else:
                        g["burst_left"] = 2
                    g["burst_next"] = now
                if g["burst_left"] > 0 and now >= g["burst_next"]:
                    src = (gx + fx * 0.45, gy + (0.98 if g["stance"] == "crouch" else 1.32), gz + fz * 0.45)
                    tgt_pt = p_chest
                    if g.get("panicked"):
                        err = 0.65 * math.sin(now * 19.3 + g["slot"])
                        tgt_pt = (p_chest[0] + err, p_chest[1] + 0.12 * math.cos(now * 13.7), p_chest[2] - err)
                    if callable(on_guard_shot):
                        on_guard_shot(g, src, tgt_pt, dist)
                    g["burst_left"] -= 1
                    g["last_shot_t"] = now
                    if g.get("panicked"):
                        g["burst_next"] = now + 0.34
                    else:
                        g["burst_next"] = now + (0.12 if g["kind"] == "heavy" else 0.16)
                    if g["burst_left"] <= 0:
                        if g.get("panicked"):
                            g["next_burst"] = now + 2.35 + 0.4 * abs(math.sin(now * 2.1))
                        else:
                            g["next_burst"] = now + (1.45 if g["kind"] == "heavy" else 1.75)
            else:
                g["stance"] = "stand"
                target = g.get("last_seen_pos")
                if target is not None:
                    _step_toward(g, world, target, g["speed"] * 0.88, dt)
                else:
                    g["moving"] = False

    return max_aw, witness_dist


def _update_witness_glimpse(scene, world, g, dt, dist):
    now = float(getattr(scene, "t", 0.0))
    px, py, pz = getattr(scene, "pos", (0.0, 0.0, 0.0))
    gx, gy, gz = g["pos"]

    if g.get("_vanish_emit_due"):
        g["_vanish_emit_due"] = False
        _emit(scene, "witness_glimpse_vanish", g)

    if g["state"] == "VANISHED" or g.get("hidden"):
        g["hidden"] = True
        g["moving"] = False
        g["stance"] = "hidden"
        return None

    # Slipping backward into darkness after trigger
    if g.get("glimpse_triggered"):
        back_x, back_z = _dir_of(g["yaw"])
        # Slip opposite its facing (northward away from the player)
        nx, nz = world.move_capsule(gx, gz, -back_x * 3.4 * dt, -back_z * 3.4 * dt, r=0.34)
        g["pos"] = (nx, gy, nz)
        g["moving"] = True
        g["stance"] = "glimpse_vanish"
        if dist < 5.2 or (now - g["glimpse_slip_t"]) >= _WITNESS_GLIMPSE_SLIP_S:
            g["state"] = "VANISHED"
            g["stance"] = "hidden"
            g["hidden"] = True
            g["moving"] = False
            return None
        return dist

    # Standing eerie and still at end of Archive Stacks, subtly tilting toward Biribel
    g["moving"] = False
    g["stance"] = "glimpse"
    g["yaw"] = _turn_toward(g["yaw"], _yaw_to(gx, gz, px, pz), 95.0 * dt)

    crouching = bool(getattr(scene, "crouching", False))
    eye_y = py + (1.05 if crouching else 1.48)
    los = not world.segment_blocked((px, eye_y, pz), (gx, gy + 1.42, gz), slack=0.25)

    lit = _in_player_beam(scene, world, gx, gy, gz, dist, max_dist=15.5, min_dot=0.86)
    fx, fz = _look_fwd_xz(scene)
    fl = math.hypot(fx, fz) or 1.0
    vx, vz = (gx - px) / max(0.01, dist), (gz - pz) / max(0.01, dist)
    staring = los and dist < 14.5 and ((fx / fl) * vx + (fz / fl) * vz > 0.90)
    if staring:
        g["glimpse_watch_t"] = float(g.get("glimpse_watch_t", 0.0)) + dt
    else:
        g["glimpse_watch_t"] = max(0.0, float(g.get("glimpse_watch_t", 0.0)) - dt * 0.5)

    near_trigger = (dist <= _WITNESS_GLIMPSE_DIST_M and los) or (dist <= 5.5)
    if near_trigger or lit or g["glimpse_watch_t"] >= _WITNESS_GLIMPSE_STARE_S:
        g["glimpse_triggered"] = True
        g["glimpse_slip_t"] = now
        g["stance"] = "glimpse_vanish"
        _emit(scene, "witness_glimpse_vanish", g)
        if dist < 5.2:
            g["state"] = "VANISHED"
            g["stance"] = "hidden"
            g["hidden"] = True
            g["moving"] = False
            return None

    return dist


def _update_witness(scene, world, g, dt, dist):
    """Un-killable survival-horror stalker with stealth, enrage, lunge & banish."""
    now = float(getattr(scene, "t", 0.0))
    if g.get("_vanish_emit_due"):
        g["_vanish_emit_due"] = False
        _emit(scene, "witness_glimpse_vanish", g)
    if g.get("_banish_emit_due"):
        g["_banish_emit_due"] = False
        _emit(scene, "witness_banish", g)
    if g.get("_init_seen_t"):
        g["_init_seen_t"] = False
        g["last_seen_t"] = now

    if g.get("glimpse") or g["state"] in ("GLIMPSE", "VANISHED"):
        return _update_witness_glimpse(scene, world, g, dt, dist)

    px, py, pz = getattr(scene, "pos", (0.0, 0.0, 0.0))
    crouching = bool(getattr(scene, "crouching", False))
    flashlight_on = bool(getattr(scene, "flashlight_on", False))
    on_witness_strike = getattr(scene, "on_witness_strike", None)

    gx, gy, gz = g["pos"]
    g["lunge_cd"] = max(0.0, float(g.get("lunge_cd", 0.0)) - dt)
    g["listen_cd"] = max(0.0, float(g.get("listen_cd", 0.0)) - dt)
    edge = float(g.get("speed_edge", 1.0))

    # ── RETREAT (flee into dark -> vanish -> unseen flank re-emerge) ───
    if g["state"] == "RETREAT":
        if g.get("retreat_phase") == "hidden" or g.get("hidden"):
            g["hidden"] = True
            g["moving"] = False
            g["stance"] = "hidden"
            if now >= float(g.get("banished_until", -9.0)):
                lfx, lfz = _look_fwd_xz(scene)
                spawn_pos = _pick_shadow_anchor(
                    (px, pz),
                    world=world,
                    look_fwd=(lfx, 0.0, lfz),
                    min_dist=10.0,
                    prefer_far=False,
                    prefer_behind=True,
                    prefer_unseen=True,
                )
                sx, sy, sz = spawn_pos
                g["pos"] = (sx, sy, sz)
                g["yaw"] = _yaw_to(sx, sz, px, pz)
                g["hidden"] = False
                g["state"] = "STALK"
                g["stance"] = "stalk"
                g["retreat_phase"] = ""
                g["knock_vel"] = (0.0, 0.0)
                # Hunt back toward where it was banished — NOT player's new hiding spot!
                origin = g.get("retreat_from_xz") or (px, pz)
                g["last_seen_pos"] = (float(origin[0]), float(origin[1]))
                g["last_seen_t"] = now
                g["listen_t"] = 0.0
                g["beam_rage_t"] = 0.0
                g["close_rage_t"] = 0.0
                _emit(scene, "witness_reemerge", g, spawn_pos)
                return math.hypot(px - sx, pz - sz)
            return None

        # Fleeing scramble before slipping into shadow
        _apply_knock(g, world, dt)
        gx, gy, gz = g["pos"]
        tgt = g.get("retreat_target")
        if tgt is None:
            origin = g.get("retreat_from_xz") or (px, pz)
            tx, _ty, tz = _pick_shadow_anchor(origin, world=world, min_dist=10.0, prefer_far=True)
            tgt = (tx, tz)
            g["retreat_target"] = tgt
        _step_toward(g, world, tgt, g["speed"] * 1.48 * edge, dt, turn_rate=420.0)
        g["stance"] = "retreat"
        gx, gy, gz = g["pos"]
        eye_y = py + (1.05 if crouching else 1.48)
        flee_dist = math.hypot(px - gx, pz - gz)
        has_los = not world.segment_blocked((px, eye_y, pz), (gx, gy + 1.40, gz), slack=0.22)
        flee_elapsed = _WITNESS_FLEE_MAX_S - (float(g.get("retreat_flee_until", now)) - now)
        if (flee_elapsed >= 0.45 and not has_los) or flee_dist >= 12.0 or now >= float(g.get("retreat_flee_until", now)):
            g["pos"] = (tgt[0], gy, tgt[1])
            g["retreat_phase"] = "hidden"
            g["hidden"] = True
            g["moving"] = False
            g["stance"] = "hidden"
            return None
        return flee_dist

    # ── STAGGER (heavy blast / melee shove opening) ─────────────────────
    if g["state"] == "STAGGER":
        _apply_knock(g, world, dt)
        g["moving"] = False
        g["stance"] = "stagger"
        g["yaw"] = _turn_toward(g["yaw"], _yaw_to(g["pos"][0], g["pos"][2], px, pz), 160.0 * dt)
        if now >= float(g.get("stagger_until", -9.0)):
            g["state"] = "STALK"
            g["stance"] = "stalk"
        return math.hypot(px - g["pos"][0], pz - g["pos"][2])

    # ── LUNGE (0.22 s telegraphed strike + recovery cooldown) ───────────
    if g["state"] == "LUNGE":
        g["stance"] = "lunge"
        strike_at = float(g.get("lunge_strike_at", now))
        end_at = float(g.get("lunge_end_at", now))
        if not g.get("lunge_hit_done"):
            if now < strike_at:
                _step_toward(g, world, (px, pz), g["speed"] * 1.42 * edge, dt, turn_rate=540.0)
                return math.hypot(px - g["pos"][0], pz - g["pos"][2])
            g["lunge_hit_done"] = True
            g["lunge_cd"] = _WITNESS_LUNGE_CD_S
            gx, gy, gz = g["pos"]
            strike_d = math.hypot(px - gx, pz - gz)
            eye_y = py + (1.05 if crouching else 1.48)
            if strike_d <= _WITNESS_LUNGE_HIT_M and not world.segment_blocked(
                (gx, gy + 1.35, gz), (px, eye_y, pz), slack=0.22
            ):
                if callable(on_witness_strike):
                    on_witness_strike(g)
        else:
            g["moving"] = False
            g["stance"] = "recover"
        if now >= end_at:
            g["state"] = "STALK"
            g["stance"] = "stalk"
        return math.hypot(px - g["pos"][0], pz - g["pos"][2])

    # ── Shared Witness sensing & beam-exposure logic ────────────────────
    eye_y = py + (1.05 if crouching else 1.48)
    w_eye = (gx, gy + 1.48, gz)
    los = not world.segment_blocked(w_eye, (px, eye_y, pz), slack=0.22)
    fx, fz = _dir_of(g["yaw"])
    vx, vz = (px - gx) / max(0.01, dist), (pz - gz) / max(0.01, dist)
    dot = fx * vx + fz * vz

    if flashlight_on:
        can_see = los and ((dist <= 18.5 and dot > -0.15) or dist <= 11.0)
    elif crouching:
        # True stealth: outside ~3.2 m (or behind walls) Witness cannot see you!
        can_see = los and (dist <= _WITNESS_STEALTH_DETECT_M)
    else:
        can_see = los and ((dist <= 10.0 and dot > 0.10) or dist <= 4.8)

    in_beam = _in_player_beam(scene, world, gx, gy, gz, dist, max_dist=16.0, min_dot=0.88)
    g["_in_beam"] = in_beam

    if can_see:
        g["last_seen_pos"] = (px, pz)
        g["last_seen_t"] = now
        g["listen_t"] = 0.0

    # Flashlight close-range provocation / lingering rage meters
    if in_beam and dist < _WITNESS_BEAM_RANGE_M:
        g["beam_rage_t"] = float(g.get("beam_rage_t", 0.0)) + dt
    else:
        g["beam_rage_t"] = max(0.0, float(g.get("beam_rage_t", 0.0)) - dt * 0.50)

    if can_see and dist < _WITNESS_CLOSE_RAGE_M:
        g["close_rage_t"] = float(g.get("close_rage_t", 0.0)) + dt
    else:
        g["close_rage_t"] = max(0.0, float(g.get("close_rage_t", 0.0)) - dt * 0.65)

    def _begin_lunge():
        was_enraged = g["state"] == "ENRAGED"
        g["state"] = "LUNGE"
        g["stance"] = "lunge"
        g["enrage_phase"] = ""
        g["beam_rage_t"] = 0.0
        g["close_rage_t"] = 0.0
        if was_enraged:
            g["enrage_cd_until"] = now + _WITNESS_ENRAGE_CD_S
        g["lunge_t"] = now
        g["lunge_strike_at"] = now + _WITNESS_LUNGE_WINDUP_S
        g["lunge_end_at"] = now + _WITNESS_LUNGE_TOTAL_S
        g["lunge_hit_done"] = False
        g["moving"] = False
        g["yaw"] = _yaw_to(gx, gz, px, pz)
        _emit(scene, "witness_lunge", g)

    def _begin_enrage():
        g["state"] = "ENRAGED"
        g["enrage_phase"] = "windup"
        g["enrage_t"] = now
        g["enrage_until"] = now + _WITNESS_ENRAGE_WINDUP_S
        g["pending_enrage"] = False
        g["listen_t"] = 0.0
        g["moving"] = False
        g["stance"] = "enrage_windup"
        g["yaw"] = _yaw_to(gx, gz, px, pz)
        _emit(scene, "witness_enrage", g)

    # ── ENRAGED (0.45 s windup -> sprint burst -> recovery) ─────────────
    if g["state"] == "ENRAGED":
        phase = g.get("enrage_phase") or "charge"
        if phase == "windup":
            g["moving"] = False
            g["stance"] = "enrage_windup"
            g["yaw"] = _turn_toward(g["yaw"], _yaw_to(gx, gz, px, pz), 360.0 * dt)
            if now >= float(g.get("enrage_until", now)):
                g["enrage_phase"] = "charge"
                g["enrage_t"] = now
                g["enrage_until"] = now + _WITNESS_ENRAGE_CHARGE_S
                g["stance"] = "enrage_charge"
            return dist
        if phase == "charge":
            if can_see and dist <= _WITNESS_LUNGE_RANGE_M and g["lunge_cd"] <= 0.0:
                _begin_lunge()
                return dist
            tgt = (px, pz) if can_see else (g.get("last_seen_pos") or None)
            if tgt is not None:
                arrived = _step_toward(g, world, tgt, g["speed"] * 1.38 * edge, dt, turn_rate=460.0)
                g["stance"] = "enrage_charge"
                if arrived and not can_see:
                    g["enrage_until"] = min(float(g.get("enrage_until", now)), now)
            else:
                g["enrage_until"] = min(float(g.get("enrage_until", now)), now)
            if now >= float(g.get("enrage_until", now)):
                g["enrage_phase"] = "recover"
                g["enrage_t"] = now
                g["enrage_until"] = now + _WITNESS_ENRAGE_RECOVER_S
                g["moving"] = False
                g["stance"] = "recover"
            return math.hypot(px - g["pos"][0], pz - g["pos"][2])
        # recovery breath window
        g["moving"] = False
        g["stance"] = "recover"
        if now >= float(g.get("enrage_until", now)):
            g["state"] = "STALK"
            g["stance"] = "stalk"
            g["enrage_phase"] = ""
            g["beam_rage_t"] = 0.0
            g["close_rage_t"] = 0.0
            g["enrage_cd_until"] = now + _WITNESS_ENRAGE_CD_S
        return dist

    # ── STALK (default eerie stealth-respecting pursuit) ────────────────
    if can_see and dist <= _WITNESS_LUNGE_RANGE_M and g["lunge_cd"] <= 0.0:
        _begin_lunge()
        return dist

    if now >= float(g.get("enrage_cd_until", -9.0)):
        if (g.get("pending_enrage")
                or g["beam_rage_t"] >= _WITNESS_BEAM_RAGE_S
                or g["close_rage_t"] >= _WITNESS_CLOSE_RAGE_S):
            _begin_enrage()
            return dist

    # Brief dead-still listening pauses when LOS is broken
    if g.get("listen_t", 0.0) > 0.0 and not can_see:
        g["listen_t"] = max(0.0, float(g["listen_t"]) - dt)
        g["moving"] = False
        g["stance"] = "listen"
        g["yaw"] = (g["yaw"] + math.sin(now * 2.4 + g["slot"]) * 38.0 * dt) % 360.0
        return dist

    # Flinch slowdown when pinned briefly by flashlight before enraging
    spd = g["speed"] * (0.68 if in_beam else 0.88) * edge

    if can_see:
        g["stance"] = "stalk"
        _step_toward(g, world, (px, pz), spd, dt, turn_rate=300.0)
        if dist < 6.0:
            g["yaw"] = _turn_toward(g["yaw"], _yaw_to(g["pos"][0], g["pos"][2], px, pz), 360.0 * dt)
        return math.hypot(px - g["pos"][0], pz - g["pos"][2])

    # Respect stealth: only pursue last known position/noise, then listen & patrol
    last_pos = g.get("last_seen_pos")
    if last_pos is not None and (now - float(g.get("last_seen_t", -9.0))) <= 9.0:
        if g["listen_cd"] <= 0.0 and math.hypot(last_pos[0] - gx, last_pos[1] - gz) > 2.2:
            g["listen_t"] = 1.35 + 0.45 * abs(math.sin(now * 1.7))
            g["listen_cd"] = 6.2
            g["moving"] = False
            g["stance"] = "listen"
            _emit(scene, "witness_listen", g)
            return dist
        g["stance"] = "stalk"
        if _step_toward(g, world, last_pos, spd * 0.84, dt, turn_rate=260.0):
            g["last_seen_pos"] = None
            g["listen_t"] = 1.8
            g["listen_cd"] = 5.5
            g["moving"] = False
            g["stance"] = "listen"
            _emit(scene, "witness_listen", g)
        return math.hypot(px - g["pos"][0], pz - g["pos"][2])

    # Slow eerie prowl between shadow anchors (no psychic player tracking!)
    p_fn = _tile_fn(world)
    aidx = int(g.get("patrol_anchor_idx", 0)) % len(_SHADOW_ANCHORS)
    ax, _ay, az = p_fn(*_SHADOW_ANCHORS[aidx])
    g["stance"] = "stalk"
    if _step_toward(g, world, (ax, az), spd * 0.72, dt, turn_rate=220.0):
        g["patrol_anchor_idx"] = (aidx + 3) % len(_SHADOW_ANCHORS)
        g["listen_t"] = 1.6
        g["listen_cd"] = 4.5
        g["stance"] = "listen"
        _emit(scene, "witness_listen", g)
    return math.hypot(px - g["pos"][0], pz - g["pos"][2])
