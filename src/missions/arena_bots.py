"""Headless AI Bot Fill director for Call of Acaristan Multiplayer.

Host-only, stdlib + ``missions`` + ``net.protocol`` (zero pygame display/UI).
Every bot feeds ordinary inputs through ``session._accept_input``, so bots obey
identical speed, reload, spread, pickup, team, smoke-LOS, and Defusal rules.
"""
from collections import deque
import math
import random

from core import appearance
from core.config import TILE_SIZE
from missions import arena_utility as AU
from net import protocol as P

BOT_ID_BASE = 100
BOT_NAMES = (
    "KOVA-04", "DANU-11", "SORIN-7", "RADU-19",
    "ILIE-08", "TUDOR-3", "MIHAI-6",
)
_BOT_COATS = ("olive", "slate", "charcoal", "navy", "khaki", "rust")


def is_bot_id(pid):
    try:
        return int(pid) >= BOT_ID_BASE
    except (TypeError, ValueError):
        return False


def _fresh_mem(st=None):
    return {
        "seq": 1,
        "aim": float((st or {}).get("angle", 0.0)),
        "strafe": 1, "strafe_until": 0,
        "goal": None, "goal_until": 0, "wp": None, "wp_until": 0,
        "last_pos": (float((st or {}).get("x", 0.0)), float((st or {}).get("y", 0.0))),
        "stuck": 0, "bought_r": 0, "util_cd": 0,
    }


class BotDirector(object):
    """Manages optional AI operators in a host ``ArenaSim``."""

    def __init__(self, sim, seed=4471):
        self.sim = sim
        self.rng = random.Random(seed)
        self.bot_ids = []
        self._mem = {}          # pid -> per-bot tactical memory
        self._grid_cache = None
        self._walkable = None
        self._build_grid(sim.map_name, sim.rules.map_rows)

    def _build_grid(self, map_name, rows):
        from missions import arena as AR
        h = len(rows)
        w = max(len(r) for r in rows) if h else 0
        blocked = [[False] * w for _ in range(h)]
        for r, line in enumerate(rows):
            for c, ch in enumerate(line):
                if ch in AR.SOLID_TILES or ch == "+" or ch == "=":
                    blocked[r][c] = True
        for pr in AR.build_prop_rects(map_name, rows):
            c0 = max(0, int(pr.x // TILE_SIZE))
            c1 = min(w - 1, int((pr.right - 1) // TILE_SIZE))
            r0 = max(0, int(pr.y // TILE_SIZE))
            r1 = min(h - 1, int((pr.bottom - 1) // TILE_SIZE))
            for rr in range(r0, r1 + 1):
                for cc in range(c0, c1 + 1):
                    blocked[rr][cc] = True
        self._grid_cache = (w, h, blocked)
        self._walkable = [
            ((c + 0.5) * TILE_SIZE, (r + 0.5) * TILE_SIZE)
            for r in range(h) for c in range(w) if not blocked[r][c]
        ]

    def _next_step_toward(self, sx, sy, gx, gy):
        """Lightweight tile BFS returning the next open waypoint (wx, wy)."""
        w, h, blocked = self._grid_cache
        sc = max(0, min(w - 1, int(sx // TILE_SIZE)))
        sr = max(0, min(h - 1, int(sy // TILE_SIZE)))
        gc = max(0, min(w - 1, int(gx // TILE_SIZE)))
        gr = max(0, min(h - 1, int(gy // TILE_SIZE)))
        if (sc, sr) == (gc, gr):
            return (gx, gy)
        q = deque([(gc, gr)])
        parent = {(gc, gr): None}
        steps = 0
        while q and steps < 520:
            steps += 1
            c, r = q.popleft()
            if (c, r) == (sc, sr):
                break
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nc, nr = c + dc, r + dr
                if 0 <= nc < w and 0 <= nr < h and (nc, nr) not in parent:
                    if not blocked[nr][nc] or (nc, nr) == (sc, sr):
                        parent[(nc, nr)] = (c, r)
                        q.append((nc, nr))
        nxt = parent.get((sc, sr))
        if nxt is None:
            return (gx, gy)
        nxt2 = parent.get(nxt)
        tc, tr = nxt2 if nxt2 is not None else nxt
        return ((tc + 0.5) * TILE_SIZE, (tr + 0.5) * TILE_SIZE)

    def set_count(self, desired, max_total=8):
        """Add or remove bots so total seated players stay <= ``max_total``."""
        desired = max(0, min(len(BOT_NAMES), int(desired)))
        humans = [p for p in self.sim.players if not is_bot_id(p)]
        cap_bots = max(0, min(desired, max_total - len(humans)))
        while len(self.bot_ids) > cap_bots:
            pid = self.bot_ids.pop()
            self._mem.pop(pid, None)
            self.sim.remove_player(pid)
        used = set(self.sim.players.keys())
        idx = 0
        while len(self.bot_ids) < cap_bots and idx < len(BOT_NAMES):
            pid = BOT_ID_BASE + idx
            idx += 1
            if pid in used:
                continue
            name = BOT_NAMES[(pid - BOT_ID_BASE) % len(BOT_NAMES)]
            look = dict(appearance.DEFAULT)
            look["coat"] = _BOT_COATS[(pid - BOT_ID_BASE) % len(_BOT_COATS)]
            self.sim.add_player(pid, name, look)
            self.bot_ids.append(pid)
            self._mem[pid] = _fresh_mem(self.sim.players.get(pid))
        return len(self.bot_ids)

    def _bot_buy_defusal(self, pid, mem):
        df = self.sim.defusal
        if df is None or mem.get("bought_r") == df.round_num:
            return
        if not df.can_buy(self.sim, pid):
            return
        mem["bought_r"] = df.round_num
        cash = df.cash.get(pid, 0)
        st = self.sim.players.get(pid) or {}
        team = st.get("team", -1)
        if df.is_pistol_round():
            if df.is_defender(team) and cash >= 750:
                self.sim.buy_item(pid, "defuse_kit")
                self.sim.buy_item(pid, "smoke")
            elif cash >= 500:
                self.sim.buy_item(pid, "kevlar")
            elif cash >= 450:
                self.sim.buy_item(pid, "supp_pistol")
            return
        for wid_id, min_c in (("akm", 3500), ("os12", 2900), ("kg74u", 2400),
                              ("k9", 1700), ("shotgun", 1500)):
            if cash >= min_c:
                self.sim.buy_item(pid, wid_id)
                break
        cash = df.cash.get(pid, 0)
        if cash >= 800:
            self.sim.buy_item(pid, "helmet")
        elif cash >= 500:
            self.sim.buy_item(pid, "kevlar")
        cash = df.cash.get(pid, 0)
        if df.is_defender(team) and cash >= 300:
            self.sim.buy_item(pid, "defuse_kit")
        if df.cash.get(pid, 0) >= 250:
            self.sim.buy_item(pid, self.rng.choice(("smoke", "flash", "molotov")))

    def step(self):
        """Generate one authoritative input tick for every active bot."""
        from missions import arena as AR
        sim = self.sim
        if sim is None or not self.bot_ids:
            return
        t = sim.tick
        walls = sim.walls
        util = getattr(sim, "utility", None)
        smoke_zones = util.zones if util is not None else ()
        df = sim.defusal

        for pid in list(self.bot_ids):
            st = sim.players.get(pid)
            if st is None or st.get("dead"):
                continue
            mem = self._mem.setdefault(pid, _fresh_mem(st))
            if df is not None and not getattr(sim, "warmup", False):
                self._bot_buy_defusal(pid, mem)

            px, py = st["x"], st["y"]
            my_team = sim.rules.team_of(pid)
            team_mode = sim.rules.mode in (AR.MODE_TDM, AR.MODE_DEFUSAL)

            # 1. Scan visible enemies (wall LOS + smoke occlusion)
            best_enemy = None
            best_d = 1e9
            for opid, ost in sim.players.items():
                if opid == pid or ost.get("dead"):
                    continue
                if team_mode and my_team != AR.TEAM_NONE and sim.rules.team_of(opid) == my_team:
                    continue
                d = math.hypot(ost["x"] - px, ost["y"] - py)
                if d < best_d and d < 1650.0:
                    if (AR._has_wall_los((px, py), (ost["x"], ost["y"]), walls)
                            and not AU.smoke_blocks_segment(smoke_zones, px, py, ost["x"], ost["y"])):
                        best_d = d
                        best_enemy = ost

            # 2. Pick strategic objective / patrol goal
            buttons = 0
            want_wpn = None
            want_throw = 0
            want_melee = False

            owned = AR.owned_weapons(st)
            if len(owned) > 1 and st["weapon"] == P.WPN_PISTOL:
                want_wpn = next((w for w in owned if w != P.WPN_PISTOL), None)

            interact_hold = False
            if df is not None and not getattr(sim, "warmup", False):
                is_atk = df.is_attacker(my_team)
                if is_atk and df.bomb_state == "carried" and df.bomb_carrier == pid:
                    sites = list(df.site_centers.values())
                    if sites:
                        if mem["goal"] not in sites:
                            mem["goal"] = self.rng.choice(sites)
                        gx, gy = mem["goal"]
                        if math.hypot(gx - px, gy - py) < 56.0 and best_enemy is None:
                            interact_hold = True
                elif not is_atk and df.bomb_state == "planted":
                    bx, by = df.bomb_pos
                    mem["goal"] = (bx, by)
                    if math.hypot(bx - px, by - py) <= 68.0 and best_enemy is None:
                        interact_hold = True
                elif mem["goal"] is None or t >= mem["goal_until"]:
                    sites = list(df.site_centers.values())
                    if sites:
                        mem["goal"] = self.rng.choice(sites)
                        mem["goal_until"] = t + 240
            else:
                if mem["goal"] is None or t >= mem["goal_until"] or math.hypot(
                        mem["goal"][0] - px, mem["goal"][1] - py) < 42.0:
                    cand = None
                    if st["hp"] < 60:
                        hps = [p for p in sim.pickup_items
                               if p["kind"] == "health" and p["ready_at"] <= t]
                        if hps:
                            p = min(hps, key=lambda it: math.hypot(it["x"] - px, it["y"] - py))
                            cand = (p["x"], p["y"])
                    if cand is None and len(owned) <= 1:
                        wpns = [p for p in sim.pickup_items
                                if p["kind"] == "weapon" and p["ready_at"] <= t]
                        if wpns:
                            p = min(wpns, key=lambda it: math.hypot(it["x"] - px, it["y"] - py))
                            cand = (p["x"], p["y"])
                    if cand is None and self._walkable:
                        cand = self.rng.choice(self._walkable)
                    mem["goal"] = cand
                    mem["goal_until"] = t + self.rng.randint(150, 280)

            # 3. Waypoint & combat steering
            mx, my = 0, 0
            if interact_hold:
                buttons |= P.F_INTERACT
            elif best_enemy is not None:
                dx = best_enemy["x"] - px
                dy = best_enemy["y"] - py
                tgt_ang = math.degrees(math.atan2(dy, dx)) % 360.0
                diff = (tgt_ang - mem["aim"] + 180.0) % 360.0 - 180.0
                mem["aim"] = (mem["aim"] + max(-11.0, min(11.0, diff * 0.34))) % 360.0
                if t >= mem["strafe_until"]:
                    mem["strafe"] = self.rng.choice((-1, 1))
                    mem["strafe_until"] = t + self.rng.randint(24, 58)
                perp = math.radians(tgt_ang + 90.0 * mem["strafe"])
                rad_m = math.radians(tgt_ang)
                push = 0.55 if best_d > 380.0 else (-0.55 if best_d < 160.0 else 0.0)
                vx = math.cos(perp) * 0.8 + math.cos(rad_m) * push
                vy = math.sin(perp) * 0.8 + math.sin(rad_m) * push
                mx = -1 if vx < -0.25 else (1 if vx > 0.25 else 0)
                my = -1 if vy < -0.25 else (1 if vy > 0.25 else 0)
                want_melee = (best_d < AR.MELEE_REACH * 0.85 and abs(diff) < 30.0
                              and st.get("melee_cd", 0) <= 0 and self.rng.random() < 0.10)
                if abs(diff) < 16.0:
                    wstats = AR.weapon_stats(st["weapon"])
                    if wstats.get("semi"):
                        if (t % 16) < 4:
                            buttons |= P.F_FIRING
                    else:
                        if (t % 28) < 18:
                            buttons |= P.F_FIRING
                if (util is not None and util.carried(pid) and t >= mem["util_cd"]
                        and 200.0 < best_d < 620.0 and self.rng.random() < 0.008):
                    want_throw = 255
                    mem["util_cd"] = t + 360
            elif mem["goal"] is not None:
                if mem["wp"] is None or t >= mem["wp_until"] or math.hypot(
                        mem["wp"][0] - px, mem["wp"][1] - py) < 28.0:
                    mem["wp"] = self._next_step_toward(px, py, mem["goal"][0], mem["goal"][1])
                    mem["wp_until"] = t + 36
                wx, wy = mem["wp"]
                dx, dy = wx - px, wy - py
                mx = -1 if dx < -10.0 else (1 if dx > 10.0 else 0)
                my = -1 if dy < -10.0 else (1 if dy > 10.0 else 0)
                if dx * dx + dy * dy > 16.0:
                    want_ang = math.degrees(math.atan2(dy, dx)) % 360.0
                    diff = (want_ang - mem["aim"] + 180.0) % 360.0 - 180.0
                    mem["aim"] = (mem["aim"] + max(-9.0, min(9.0, diff * 0.25))) % 360.0
                buttons |= P.F_SPRINTING
                if math.hypot(px - mem["last_pos"][0], py - mem["last_pos"][1]) < 0.4:
                    mem["stuck"] += 1
                    if mem["stuck"] > 22:
                        mem["goal"] = self.rng.choice(self._walkable) if self._walkable else None
                        mem["wp"] = None
                        mem["stuck"] = 0
                else:
                    mem["stuck"] = 0
                    mem["last_pos"] = (px, py)

            wstats = AR.weapon_stats(st["weapon"])
            if best_enemy is None and st["ammo"] < max(1, wstats["mag"] // 2):
                buttons |= P.F_RELOAD

            aim_send = mem["aim"]
            if buttons & P.F_FIRING:
                aim_send = (aim_send + self.rng.uniform(-3.2, 3.2)) % 360.0

            inp = {
                "t": P.T_INPUT,
                "q": mem["seq"],
                "mx": mx, "my": my,
                "a": aim_send,
                "b": buttons,
                "p": 0.0,
            }
            if want_wpn is not None:
                inp["w"] = want_wpn
            if want_throw:
                inp["th"] = want_throw
            if want_melee:
                inp["me"] = 1
            mem["seq"] = (mem["seq"] + 1) & 0xFFFFFFFF
            sim.session._accept_input(inp, peer_id=pid)
