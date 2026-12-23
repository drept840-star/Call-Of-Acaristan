"""Headless, host-authoritative tactical utility for Multiplayer arenas.

Supports three Eastern-bloc grounded throwables across FFA, TDM, and Defusal:
  * ``UTIL_SMOKE`` (1)   — RGD-S smoke canister (12 s LOS & nameplate blocker)
  * ``UTIL_MOLOTOV`` (2) — Molotov incendiary (7.5 s burning denial zone, 20 DPS)
  * ``UTIL_FLASH`` (3)   — Zarya-2 stun grenade (LOS + facing-angle blind)

Pure Python + ``net.protocol`` only (zero pygame display/UI imports) so
headless hosts and smoke tests execute identical physics and wire state.
"""
import math

from net import protocol as P

TICK_RATE = P.TICK_RATE

UTIL_SMOKE = 1
UTIL_MOLOTOV = 2
UTIL_FLASH = 3
UTIL_IDS = (UTIL_SMOKE, UTIL_MOLOTOV, UTIL_FLASH)

UTIL_NAMES = {
    UTIL_SMOKE: "SMOKE",
    UTIL_MOLOTOV: "MOLOTOV",
    UTIL_FLASH: "FLASH",
}
UTIL_BY_ITEM_ID = {
    "smoke": UTIL_SMOKE,
    "molotov": UTIL_MOLOTOV,
    "flash": UTIL_FLASH,
}

# Event sub-codes carried in P.EV_UTIL slot b
UEV_THROW = 1
UEV_SMOKE_BLOOM = 2
UEV_MOLOTOV_BURN = 3
UEV_FLASH_BURST = 4
UEV_FLASH_HIT = 5

MAX_UTILITY_CARRY = 2

# Physics & zone tuning (sim px, 1 tile = 64 px, K_3D = 0.025 m/px -> 40 px/m)
THROW_SPEED_PX = 12.4        # horizontal speed per tick (~18.6 m/s)
GRAVITY_M_S2 = 14.0
SMOKE_FUSE_TICKS = int(TICK_RATE * 1.25)
SMOKE_LIFE_TICKS = TICK_RATE * 12
SMOKE_RADIUS_PX = 136.0      # 3.4 m

MOLOTOV_MAX_TICKS = int(TICK_RATE * 1.05)
MOLOTOV_LIFE_TICKS = int(TICK_RATE * 7.5)
MOLOTOV_RADIUS_PX = 110.0    # 2.75 m
MOLOTOV_TICK_GAP = 15        # 4 ticks/sec -> 5 dmg * 4 = 20 DPS
MOLOTOV_TICK_DMG = 5

FLASH_FUSE_TICKS = int(TICK_RATE * 1.30)
FLASH_RANGE_PX = 480.0       # 12.0 m


def _seg_circle_hit(ax, ay, bx, by, cx, cy, r):
    """True when line segment AB intersects circle (cx, cy, r)."""
    dx, dy = bx - ax, by - ay
    seg_sq = dx * dx + dy * dy
    if seg_sq < 1e-6:
        return (ax - cx) ** 2 + (ay - cy) ** 2 <= r * r
    t = max(0.0, min(1.0, ((cx - ax) * dx + (cy - ay) * dy) / seg_sq))
    px = ax + dx * t
    py = ay + dy * t
    return (px - cx) ** 2 + (py - cy) ** 2 <= r * r


def smoke_blocks_segment(zones, ax, ay, bx, by):
    """True if any active wire or live smoke zone intersects segment AB."""
    for z in (zones or ()):
        if isinstance(z, dict):
            if z.get("kind") != UTIL_SMOKE:
                continue
            cx, cy, rad = z["x"], z["y"], z["r"]
        elif isinstance(z, (list, tuple)) and len(z) >= 5:
            if int(z[1]) != UTIL_SMOKE:
                continue
            cx, cy, rad = float(z[2]), float(z[3]), float(z[4])
        else:
            continue
        if _seg_circle_hit(ax, ay, bx, by, cx, cy, rad * 0.92):
            return True
    return False


def _point_hits_walls(x, y, walls, pad=6.0):
    for w in walls:
        if (w.x - pad <= x <= w.right + pad
                and w.y - pad <= y <= w.bottom + pad):
            return True
    return False


class UtilitySystem(object):
    """Authoritative per-match throwable inventory, projectiles & active zones."""

    def __init__(self):
        self.inv = {}            # pid -> [UTIL_*, ...]
        self.projs = []          # active thrown canisters/bottles
        self.zones = []          # active smoke / fire zones
        self._next_id = 1
        self._arena_cycle = {}   # pid -> spawn rotation index

    def reset(self):
        self.inv = {}
        self.projs = []
        self.zones = []
        self._arena_cycle = {}

    def clear_world(self):
        """Clear active projectiles & zones (e.g. Defusal round start)."""
        self.projs = []
        self.zones = []

    def clear_player(self, pid):
        self.inv.pop(int(pid), None)

    def carried(self, pid):
        return list(self.inv.get(int(pid), ()))

    def give(self, pid, kind, max_carry=MAX_UTILITY_CARRY):
        if kind not in UTIL_IDS:
            return False
        bag = self.inv.setdefault(int(pid), [])
        if len(bag) >= max_carry:
            return False
        bag.append(int(kind))
        return True

    def grant_arena_spawn(self, pid):
        """Give 1 rotating tactical utility on FFA/TDM/warmup spawn."""
        pid = int(pid)
        idx = self._arena_cycle.get(pid, pid) % len(UTIL_IDS)
        self._arena_cycle[pid] = idx + 1
        self.inv[pid] = [UTIL_IDS[idx]]

    def throw(self, sim, pid, want_kind=255):
        """Launch a carried utility from ``pid`` along their aim vector."""
        pid = int(pid)
        st = sim.players.get(pid)
        if st is None or st.get("dead"):
            return False
        bag = self.inv.get(pid)
        if not bag:
            return False
        if want_kind in UTIL_IDS and want_kind in bag:
            kind = int(want_kind)
            bag.remove(kind)
        else:
            kind = int(bag.pop(0))
        rad = math.radians(float(st.get("angle", 0.0)))
        pitch = max(-35.0, min(42.0, float(st.get("pitch", 0.0))))
        prad = math.radians(pitch)
        h_mul = max(0.45, math.cos(prad))
        vx = math.cos(rad) * THROW_SPEED_PX * h_mul
        vy = math.sin(rad) * THROW_SPEED_PX * h_mul
        vz = 4.2 + math.sin(prad) * 8.5
        sx = float(st["x"]) + math.cos(rad) * 18.0
        sy = float(st["y"]) + math.sin(rad) * 18.0
        if _point_hits_walls(sx, sy, sim.walls, pad=4.0):
            sx, sy = float(st["x"]), float(st["y"])
        fuse = (MOLOTOV_MAX_TICKS if kind == UTIL_MOLOTOV else
                FLASH_FUSE_TICKS if kind == UTIL_FLASH else SMOKE_FUSE_TICKS)
        pid_proj = self._next_id
        self._next_id += 1
        self.projs.append({
            "id": pid_proj,
            "owner": pid,
            "kind": kind,
            "x": sx, "y": sy, "z": 1.32,
            "vx": vx, "vy": vy, "vz": vz,
            "explode_at": sim.tick + fuse,
        })
        sim.events.append([P.EV_UTIL, pid, UEV_THROW, kind, sx, sy])
        sim._state_dirty = True
        return True

    def step(self, sim):
        """Advance projectiles, detonate fuses, and tick active fire zones."""
        t = sim.tick
        dt = 1.0 / float(TICK_RATE)
        walls = sim.walls
        keep_p = []
        for pr in self.projs:
            nx = pr["x"] + pr["vx"]
            ny = pr["y"] + pr["vy"]
            hit_wall = False
            if _point_hits_walls(nx, pr["y"], walls, pad=5.0):
                pr["vx"] *= -0.45
                nx = pr["x"]
                hit_wall = True
            if _point_hits_walls(nx, ny, walls, pad=5.0):
                pr["vy"] *= -0.45
                ny = pr["y"]
                hit_wall = True
            pr["x"], pr["y"] = nx, ny
            pr["vz"] -= GRAVITY_M_S2 * dt
            pr["z"] += pr["vz"] * dt
            hit_floor = False
            if pr["z"] <= 0.08:
                pr["z"] = 0.08
                hit_floor = True
                if abs(pr["vz"]) > 1.2:
                    pr["vz"] = -pr["vz"] * 0.36
                else:
                    pr["vz"] = 0.0
                pr["vx"] *= 0.72
                pr["vy"] *= 0.72
            else:
                pr["vx"] *= 0.992
                pr["vy"] *= 0.992

            shatter = (pr["kind"] == UTIL_MOLOTOV and (hit_floor or hit_wall))
            if shatter or t >= pr["explode_at"]:
                self._detonate(sim, pr)
            else:
                keep_p.append(pr)
        if len(keep_p) != len(self.projs):
            sim._state_dirty = True
        self.projs = keep_p

        keep_z = []
        for z in self.zones:
            if t >= z["until"]:
                sim._state_dirty = True
                continue
            if z["kind"] == UTIL_MOLOTOV and t >= z["next_dmg"]:
                z["next_dmg"] = t + MOLOTOV_TICK_GAP
                zx, zy, zr = z["x"], z["y"], z["r"]
                owner = z["owner"]
                owner_team = sim.rules.team_of(owner)
                for pid, st in list(sim.players.items()):
                    if st.get("dead"):
                        continue
                    if (pid != owner and sim.rules.mode != "FFA"
                            and owner_team != -1 and sim.rules.team_of(pid) == owner_team):
                        continue
                    if math.hypot(st["x"] - zx, st["y"] - zy) <= zr:
                        sim.damage(pid, MOLOTOV_TICK_DMG, killer_id=owner)
            keep_z.append(z)
        self.zones = keep_z

    def _detonate(self, sim, pr):
        t = sim.tick
        kind = pr["kind"]
        x, y, owner = pr["x"], pr["y"], pr["owner"]
        if kind == UTIL_SMOKE:
            self.zones.append({
                "id": pr["id"], "owner": owner, "kind": UTIL_SMOKE,
                "x": x, "y": y, "r": SMOKE_RADIUS_PX,
                "until": t + SMOKE_LIFE_TICKS, "tot": SMOKE_LIFE_TICKS,
                "next_dmg": 0,
            })
            sim.events.append([P.EV_UTIL, owner, UEV_SMOKE_BLOOM, 0, x, y])
        elif kind == UTIL_MOLOTOV:
            self.zones.append({
                "id": pr["id"], "owner": owner, "kind": UTIL_MOLOTOV,
                "x": x, "y": y, "r": MOLOTOV_RADIUS_PX,
                "until": t + MOLOTOV_LIFE_TICKS, "tot": MOLOTOV_LIFE_TICKS,
                "next_dmg": t + 6,
            })
            sim.events.append([P.EV_UTIL, owner, UEV_MOLOTOV_BURN, 0, x, y])
        elif kind == UTIL_FLASH:
            sim.events.append([P.EV_UTIL, owner, UEV_FLASH_BURST, 0, x, y])
            self._apply_flash(sim, owner, x, y)
        sim._state_dirty = True

    def _apply_flash(self, sim, owner, fx, fy):
        from missions import arena as AR
        for pid, st in sim.players.items():
            if st.get("dead"):
                continue
            dx = fx - st["x"]
            dy = fy - st["y"]
            dist = math.hypot(dx, dy)
            if dist > FLASH_RANGE_PX:
                continue
            if dist > 20.0 and not AR._has_wall_los((st["x"], st["y"]), (fx, fy), sim.walls):
                continue
            ang = math.radians(float(st.get("angle", 0.0)))
            lx, ly = math.cos(ang), math.sin(ang)
            dot = ((dx * lx + dy * ly) / max(1.0, dist)) if dist > 1.0 else 1.0
            dist_k = max(0.25, 1.0 - (dist / FLASH_RANGE_PX) * 0.72)
            face_k = 1.0 if dot > 0.35 else (0.55 if dot > -0.15 else 0.22)
            strength = int(round(max(15.0, min(100.0, 100.0 * dist_k * face_k))))
            sim.events.append([P.EV_UTIL, owner, UEV_FLASH_HIT,
                               (int(pid) << 8) | (strength & 0xFF), fx, fy])

    def to_wire(self, tick):
        """Compact JSON-safe dict embedded under ``match_state()['util']``."""
        inv_out = {str(p): list(bag[:4]) for p, bag in self.inv.items() if bag}
        proj_out = [
            [int(pr["id"]), int(pr["kind"]), round(pr["x"], 1),
             round(pr["y"], 1), round(pr["z"], 2)]
            for pr in self.projs[:16]
        ]
        zone_out = [
            [int(z["id"]), int(z["kind"]), round(z["x"], 1),
             round(z["y"], 1), int(round(z["r"])),
             max(0, int(z["until"] - tick)), int(z["tot"])]
            for z in self.zones[:16]
        ]
        if not inv_out and not proj_out and not zone_out:
            return {}
        return {"inv": inv_out, "proj": proj_out, "zones": zone_out}
