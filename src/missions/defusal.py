"""CS2-style Bomb Defusal rules, Buy Menu economy, and round state machine.

Host-authoritative and completely headless so online/LAN matches and unit
tests run the exact same rules:
  * First to 5 rounds wins (halftime side-swap after Round 4).
  * Pistol Rounds on Round 1 and Round 5 ($800 start, free default Sidearm).
  * 5-second Freeze Time + 12-second spawn buy window (`[B]` Buy Menu).
  * 3-minute round clock: if it expires without a plant, the team with MORE
    players alive wins the round; equal alive counts (e.g. 1v1) = DRAW.
  * Hold `[E]` inside Site A/B for 3.5s to plant SZ-84 Case Charge.
  * 40-second bomb fuse with accelerating beeps and detonation blast.
  * Hold `[E]` near planted bomb for 6.0s (3.5s with Defuse Kit) to defuse.
"""
import math

from missions import defusal_maps as DM
from net import protocol as P

TICK_RATE = P.TICK_RATE

# ── Round / match timing constants ─────────────────────────────────────────
WIN_ROUNDS = 5                  # First to 5 rounds wins the match
HALF_ROUNDS = 4                 # Halftime side-swap after Round 4 (Pistol R1 & R5)
FREEZE_TICKS = TICK_RATE * 5    # 5 s freeze time to buy & plan
BUY_GRACE_TICKS = TICK_RATE * 15  # 15 s buy window from live round start (in spawn)
ROUND_TICKS = TICK_RATE * 180   # 3:00 per round (alive-count / 1v1-draw timeout)
FUSE_TICKS = TICK_RATE * 40     # 40 s bomb fuse after plant
PLANT_TICKS = int(TICK_RATE * 3.5)       # 3.5 s hold [E] to plant
DEFUSE_TICKS = int(TICK_RATE * 6.0)      # 6.0 s hold [E] to defuse (no kit)
DEFUSE_KIT_TICKS = int(TICK_RATE * 3.5)  # 3.5 s hold [E] with Defuse Kit
ROUND_END_TICKS = TICK_RATE * 4          # 4 s round-result beat before next round
MATCH_END_TICKS = TICK_RATE * 14         # 14 s match intermission (parity with arena INTERMISSION_TICKS)

BOMB_PICKUP_RADIUS = 38.0       # sim px
BOMB_DEFUSE_RADIUS = 82.0       # sim px (~2.05 m)
BOMB_BLAST_RADIUS = 460.0       # sim px (~11.5 m lethal/heavy blast)

# ── Economy constants (4-round halves / FT5; top-tier guns must be earned) ──
START_CASH = 800                # Pistol Round starting cash (R1 & R5)
MAX_CASH = 16000
WIN_REWARD = 3000
DRAW_REWARD = 1800
LOSS_BASE = 2000                # Enough for SMG+armor or budget carbine, never top-tier
LOSS_STEP = 400                 # L1 $2000 -> L2 $2400 -> L3 $2800 -> L4 $3200
LOSS_MAX = 3200                 # Cap stays well below Bolt Sniper / Tactical LMG
PLANT_INDIVIDUAL_BONUS = 300
PLANT_TEAM_LOSS_BONUS = 500
DEFUSE_BONUS = 300
HELMET_UPGRADE_PRICE = 300
HELMET_UPGRADE_MIN_ARMOR = 50
KILL_REWARDS = {
    P.WPN_PISTOL: 300,
    P.WPN_SUPP_PISTOL: 300,
    P.WPN_K9: 600,
    P.WPN_SHOTGUN: 800,
    P.WPN_KG74U: 300,
    P.WPN_OS12: 300,
    P.WPN_AKM: 300,
    P.WPN_SNIPER: 200,
    P.WPN_LMG: 300,
    P.WPN_TACTICAL_LMG: 300,
    P.WPN_MELEE: 1500,
}


def loss_reward_for_streak(streak):
    """Anti-snowball loss bonus for a 1-based loss streak count (1..4+)."""
    s = max(1, min(4, int(streak)))
    return min(LOSS_MAX, LOSS_BASE + LOSS_STEP * (s - 1))

# ── Bomb event sub-codes carried in EV_BOMB slot b ─────────────────────────
BEV_PLANT_START = 1
BEV_PLANTED = 2
BEV_DEFUSE_START = 3
BEV_DEFUSED = 4
BEV_EXPLODED = 5
BEV_DROPPED = 6
BEV_PICKUP = 7
BEV_BEEP = 8
BEV_KEYPAD = 9
BEV_ROUND_WIN = 10
BEV_ROUND_DRAW = 11
BEV_HALFTIME = 12
BEV_BUY_OK = 13
BEV_ACTION_CANCEL = 14

# ── Primary vs Secondary weapon sets ───────────────────────────────────────
SECONDARY_WEAPONS = (P.WPN_PISTOL, P.WPN_SUPP_PISTOL)
PRIMARY_WEAPONS = (
    P.WPN_K9, P.WPN_SHOTGUN, P.WPN_KG74U, P.WPN_OS12,
    P.WPN_AKM, P.WPN_SNIPER, P.WPN_LMG, P.WPN_TACTICAL_LMG,
)

# ── Buy Menu Catalog ───────────────────────────────────────────────────────
# Ordered by category for clean UI columns & hotkeys 1-9 / F1-F3.
# Tiered pricing: Eco/SMG ($1200-$1300) -> Rifles ($1900-$2700) -> Elite ($4300-$4800).
BUY_CATALOG = (
    # Pistols
    {"id": "supp_pistol", "cat": "PISTOL", "name": "SUPPRESSED 9MM",
     "price": 450, "kind": "weapon", "slot": "secondary", "wpn": P.WPN_SUPP_PISTOL,
     "hotkey": "1", "desc": "SILENCED  ·  HIGH ACCURACY"},
    # Close Quarters
    {"id": "k9", "cat": "CQB", "name": "K-9 SMG",
     "price": 1200, "kind": "weapon", "slot": "primary", "wpn": P.WPN_K9,
     "hotkey": "2", "desc": "SUPPRESSED  ·  HOLO ADS  ·  +$600/K"},
    {"id": "shotgun", "cat": "CQB", "name": "FALLOW 12",
     "price": 1300, "kind": "weapon", "slot": "primary", "wpn": P.WPN_SHOTGUN,
     "hotkey": "3", "desc": "12GA PUMP  ·  SITE BREAKER  ·  +$800/K"},
    # Rifles
    {"id": "kg74u", "cat": "RIFLE", "name": "KG-74U",
     "price": 1900, "kind": "weapon", "slot": "primary", "wpn": P.WPN_KG74U,
     "hotkey": "4", "desc": "5.45 CARBINE  ·  FAST STRAFE"},
    {"id": "os12", "cat": "RIFLE", "name": "OS-12",
     "price": 2350, "kind": "weapon", "slot": "primary", "wpn": P.WPN_OS12,
     "hotkey": "5", "desc": "5.56 RIFLE  ·  SUPPRESSED PRECISION"},
    {"id": "akm", "cat": "RIFLE", "name": "GUARD AK",
     "price": 2700, "kind": "weapon", "slot": "primary", "wpn": P.WPN_AKM,
     "hotkey": "6", "desc": "7.62 HEAVY  ·  LETHAL HEADSHOTS"},
    {"id": "sniper", "cat": "RIFLE", "name": "BOLT SNIPER",
     "price": 4300, "kind": "weapon", "slot": "primary", "wpn": P.WPN_SNIPER,
     "hotkey": "7", "desc": "BOLT ACTION  ·  SCOPED ADS"},
    # Heavy / LMGs (Tactical LMG is the clearly superior tier)
    {"id": "lmg", "cat": "HEAVY", "name": "FIELD LMG",
     "price": 3100, "kind": "weapon", "slot": "primary", "wpn": P.WPN_LMG,
     "hotkey": "8", "desc": "100-RD BELT  ·  HEAVY SUPPRESSION"},
    {"id": "tactical_lmg", "cat": "HEAVY", "name": "TACTICAL LMG",
     "price": 4800, "kind": "weapon", "slot": "primary", "wpn": P.WPN_TACTICAL_LMG,
     "hotkey": "9", "desc": "ELITE LMG  ·  REFLEX OPTIC · HIGH DMG"},
    # Gear
    {"id": "kevlar", "cat": "GEAR", "name": "KEVLAR VEST",
     "price": 500, "kind": "armor", "helmet": False,
     "hotkey": "F1", "desc": "100 BODY ARMOR"},
    {"id": "helmet", "cat": "GEAR", "name": "VEST + HELMET",
     "price": 800, "kind": "armor", "helmet": True,
     "hotkey": "F2", "desc": "100 ARMOR + HEADSHOT PROTECTION"},
    {"id": "defuse_kit", "cat": "GEAR", "name": "DEFUSE KIT",
     "price": 300, "kind": "kit", "side": "def",
     "hotkey": "F3", "desc": "DEFENDERS ONLY  ·  3.5s DEFUSE"},
    # Tactical Utility (max 2 carried per round; thrown with [F])
    {"id": "smoke", "cat": "UTIL", "name": "RGD-S SMOKE",
     "price": 250, "kind": "util", "util_id": 1,
     "hotkey": "F4", "desc": "12s OPAQUE CLOUD  ·  BLOCKS SIGHTLINES"},
    {"id": "molotov", "cat": "UTIL", "name": "MOLOTOV",
     "price": 350, "kind": "util", "util_id": 2,
     "hotkey": "F5", "desc": "7.5s FIRE DENIAL  ·  CLEARS ANGLES"},
    {"id": "flash", "cat": "UTIL", "name": "ZARYA-2 FLASH",
     "price": 200, "kind": "util", "util_id": 3,
     "hotkey": "F6", "desc": "CONCUSSION BLIND  ·  BREACH TOOL"},
)
BUY_BY_ID = {item["id"]: item for item in BUY_CATALOG}


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


class DefusalRules(object):
    """Authoritative Bomb Defusal round & economy state (host only)."""

    def __init__(self, map_rows, win_rounds=WIN_ROUNDS):
        self.map_rows = map_rows
        self.win_rounds = max(1, int(win_rounds))
        self.half_rounds = max(1, self.win_rounds - 1)
        self.atk_spawns, self.dfn_spawns = DM.team_spawns(map_rows)
        self.site_centers = DM.site_centers(map_rows)
        self.site_bounds = DM.site_bounds(map_rows)

        # Match & round state
        self.round_num = 1
        # Rounds 1..HALF_ROUNDS: KRAP (1) attacks, IPA (0) defends.
        # Halftime swaps attacker_team -> IPA (0).
        self.attacker_team = 1          # AR.TEAM_KRAP
        self.round_scores = {0: 0, 1: 0}
        self.loss_streak = {0: 0, 1: 0}
        self.phase = "freeze"           # "freeze" | "live" | "round_end" | "match_over"
        self.phase_start = 0
        self.phase_until = FREEZE_TICKS
        self.live_start = 0
        self.match_winner_team = None
        self.last_banner = ""
        self.last_sub = ""
        self.last_win_team = -1         # -1 = draw, 0 = IPA, 1 = KRAP

        # Per-player economy & gear
        self.cash = {}                  # pid -> int
        self.helmet = {}                # pid -> bool
        self.kit = {}                   # pid -> bool
        # Match-scoped bomb telemetry for the postmatch dossier (like the
        # arena headshot/streak tables, counts survive individual rounds).
        self.plants = {}                # pid -> completed plants
        self.defuses = {}               # pid -> completed defuses

        # Bomb state
        self.bomb_state = "carried"     # "carried" | "dropped" | "planted" | "defused" | "exploded"
        self.bomb_carrier = None        # pid when carried
        self.bomb_pos = (0.0, 0.0)      # sim px when dropped/planted
        self.bomb_site = ""             # "A" | "B" | ""
        self.bomb_planted_at = 0
        self.bomb_explode_at = 0
        self._next_beep_tick = 0
        self._next_keypad_tick = 0
        self._bomb_drop_ignore_pid = None
        self._bomb_drop_ignore_until = 0

        # Active hold-[E] interaction state
        self.action_pid = None          # pid currently planting or defusing
        self.action_kind = ""           # "plant" | "defuse" | ""
        self.action_start = 0
        self.action_ticks = 1
        self.action_prog = 0.0

    @property
    def defender_team(self):
        return 0 if self.attacker_team == 1 else 1

    def is_attacker(self, team):
        return team == self.attacker_team

    def is_defender(self, team):
        return team == self.defender_team

    def is_pistol_round(self):
        return self.round_num == 1 or self.round_num == (self.half_rounds + 1)

    def register_player(self, pid):
        self.cash.setdefault(pid, START_CASH)
        self.helmet.setdefault(pid, False)
        self.kit.setdefault(pid, False)
        self.__dict__.setdefault("plants", {}).setdefault(pid, 0)
        self.__dict__.setdefault("defuses", {}).setdefault(pid, 0)

    def remove_player(self, pid):
        self.cash.pop(pid, None)
        self.helmet.pop(pid, None)
        self.kit.pop(pid, None)
        self.__dict__.get("plants", {}).pop(pid, None)
        self.__dict__.get("defuses", {}).pop(pid, None)
        if self.bomb_carrier == pid:
            self.bomb_carrier = None
        if self.action_pid == pid:
            self._clear_action()

    def _cancel_action(self, sim, pid=None):
        """Clear an active plant/defuse and notify clients immediately."""
        old_pid = self.action_pid if pid is None else pid
        if old_pid is not None and self.action_pid == old_pid:
            st = sim.players.get(old_pid) or {}
            self._clear_action()
            sim.events.append([P.EV_BOMB, old_pid, BEV_ACTION_CANCEL, 0,
                               st.get("x", 0.0), st.get("y", 0.0)])

    def _clear_action(self):
        self.action_pid = None
        self.action_kind = ""
        self.action_start = 0
        self.action_ticks = 1
        self.action_prog = 0.0

    def freeze_active(self):
        return self.phase == "freeze"

    def can_buy(self, sim, pid):
        """True when ``pid`` may buy right now (freeze time or spawn buy grace)."""
        st = sim.players.get(pid)
        if st is None or st.get("dead"):
            return False
        if self.phase == "freeze":
            return True
        if self.phase == "live":
            if sim.tick - self.live_start <= BUY_GRACE_TICKS:
                return DM.in_buy_zone(
                    self.map_rows, self.is_attacker(st.get("team", -1)),
                    st["x"], st["y"],
                )
        return False

    def price_for(self, sim, pid, item_id):
        """Effective price (accounts for helmet-only upgrade if already holding Kevlar)."""
        item = BUY_BY_ID.get(item_id)
        if item is None:
            return None
        if item["id"] == "helmet":
            st = sim.players.get(pid) or {}
            if st.get("armour", 0) >= HELMET_UPGRADE_MIN_ARMOR and not self.helmet.get(pid, False):
                return HELMET_UPGRADE_PRICE
        return int(item["price"])

    def buy_item(self, sim, pid, item_id):
        """Execute an authoritative buy request. -> (ok, reason)."""
        from missions import arena as AR
        item = BUY_BY_ID.get(item_id)
        if item is None:
            return False, "UNKNOWN ITEM"
        if not self.can_buy(sim, pid):
            return False, "BUY WINDOW CLOSED"
        st = sim.players.get(pid)
        if st is None or st.get("dead"):
            return False, "UNAVAILABLE"
        team = st.get("team", -1)
        if item.get("side") == "def" and not self.is_defender(team):
            return False, "DEFENDERS ONLY"
        self.register_player(pid)
        cost = self.price_for(sim, pid, item_id)
        if self.cash.get(pid, 0) < cost:
            return False, "INSUFFICIENT FUNDS ($%d)" % cost

        kind = item["kind"]
        if kind == "kit":
            if self.kit.get(pid, False):
                return False, "ALREADY CARRYING KIT"
            self.kit[pid] = True
            self.cash[pid] -= cost
            sim.events.append([P.EV_BOMB, pid, BEV_BUY_OK, 0, st["x"], st["y"]])
            return True, "DEFUSE KIT PURCHASED"

        if kind == "armor":
            want_helm = bool(item.get("helmet", False))
            cur_arm = int(st.get("armour", 0))
            has_helm = bool(self.helmet.get(pid, False))
            if cur_arm >= 100 and (not want_helm or has_helm):
                return False, "ARMOR ALREADY FULL"
            st["armour"] = 100
            if want_helm:
                self.helmet[pid] = True
            self.cash[pid] -= cost
            sim.events.append([P.EV_BOMB, pid, BEV_BUY_OK, 0, st["x"], st["y"]])
            return True, item["name"]

        if kind == "util":
            util = getattr(sim, "utility", None)
            if util is None:
                return False, "UNAVAILABLE"
            if not util.give(pid, int(item["util_id"])):
                return False, "UTILITY BELT FULL (MAX 2)"
            self.cash[pid] -= cost
            sim.events.append([P.EV_BOMB, pid, BEV_BUY_OK, 0, st["x"], st["y"]])
            return True, item["name"]

        # Weapon purchase (CS2 1 primary + 1 secondary slot)
        wpn = int(item["wpn"])
        slot = item["slot"]
        carry = list(AR.owned_weapons(st))
        if wpn in carry:
            # Top up magazine & reserve if already holding this exact gun? Only if not full
            stats = AR.weapon_stats(wpn)
            cur_res = AR._weapon_reserve(st, wpn)
            if st.get("mags", {}).get(wpn, 0) >= stats["mag"] and (cur_res < 0 or cur_res >= stats["reserve"]):
                return False, "ALREADY EQUIPPED"
        # Replace any other weapon in the same slot (primary or secondary)
        slot_set = PRIMARY_WEAPONS if slot == "primary" else SECONDARY_WEAPONS
        replaced = [w for w in carry if w in slot_set and w != wpn]
        for old_w in replaced:
            if old_w in carry:
                carry.remove(old_w)
            st.get("mags", {}).pop(old_w, None)
            st.get("reserve", {}).pop(old_w, None)
            # Drop replaced primary onto floor so teammates can share/upgrade!
            if slot == "primary":
                old_stats = AR.weapon_stats(old_w)
                dx, dy = AR._collide_f(st["x"], st["y"], 22.0, 0.0, sim.move_walls)
                sim._spawn_weapon_drop(
                    old_w, dx, dy, old_stats["mag"], max(0, old_stats["reserve"]),
                    ignore_pid=pid)
        st["carry"] = carry
        AR._grant(st, wpn, equip=True, tick=sim.tick)
        # Keep primary first in carry list so slot 1 = primary, slot 2 = secondary
        st["carry"] = sorted(
            st["carry"],
            key=lambda w: (0 if w in PRIMARY_WEAPONS else 1, w),
        )
        self.cash[pid] -= cost
        sim.events.append([P.EV_BOMB, pid, BEV_BUY_OK, wpn, st["x"], st["y"]])
        return True, item["name"]

    def start_round(self, sim, tick, reset_economy=False):
        """Reset positions, health, bomb carrier, and begin 5-second Freeze Time."""
        from missions import arena as AR
        self.phase = "freeze"
        self.phase_start = tick
        self.phase_until = tick + FREEZE_TICKS
        self.live_start = self.phase_until
        self._clear_action()
        self.bomb_state = "carried"
        self.bomb_carrier = None
        self.bomb_site = ""
        self.bomb_planted_at = 0
        self.bomb_explode_at = 0
        self._next_beep_tick = 0
        self._next_keypad_tick = 0
        self._bomb_drop_ignore_pid = None
        self._bomb_drop_ignore_until = 0
        sim.dropped_pickups = []
        sim.rules.respawn.clear()

        atk_i = 0
        dfn_i = 0
        atk_pids = []
        for pid in sorted(sim.players):
            st = sim.players[pid]
            self.register_player(pid)
            team = st.get("team", 0)
            is_atk = self.is_attacker(team)
            if is_atk:
                atk_pids.append(pid)
                pts = self.atk_spawns or sim.rules.spawns
                pos = pts[atk_i % len(pts)] if pts else (128, 128)
                atk_i += 1
            else:
                pts = self.dfn_spawns or sim.rules.spawns
                pos = pts[dfn_i % len(pts)] if pts else (128, 128)
                dfn_i += 1

            survived = (not st.get("dead", False)) and (self.round_num > 1) and (not reset_economy)
            if reset_economy:
                self.cash[pid] = START_CASH
                self.helmet[pid] = False
                self.kit[pid] = False

            st["x"], st["y"] = float(pos[0]), float(pos[1])
            st["dead"] = False
            st["hp"] = AR.MAX_HP
            st["reload"] = 0
            st["cooldown"] = 0
            st["muzzle"] = 0
            st["melee"] = 0
            st["spread"] = AR.SPREAD_MIN
            st["dry_latch"] = False
            st["fire_latch"] = False
            st["next_fire"] = {}
            sim.rules.note_position(pid, (st["x"], st["y"]))
            sim.rules.spawned_at[pid] = tick - AR.SPAWN_PROTECT_TICKS  # no spawn invuln in defusal

            util = getattr(sim, "utility", None)
            if not survived:
                st["armour"] = 0
                self.helmet[pid] = False
                if util is not None:
                    util.clear_player(pid)
                if not self.is_defender(team):
                    self.kit[pid] = False
                else:
                    self.kit[pid] = False
                st["carry"] = [P.WPN_PISTOL]
                st["mags"] = {P.WPN_PISTOL: AR.weapon_stats(P.WPN_PISTOL)["mag"]}
                st["reserve"] = {P.WPN_PISTOL: -1}
                st["weapon"] = P.WPN_PISTOL
                st["ammo"] = AR.weapon_stats(P.WPN_PISTOL)["mag"]
            else:
                # Survivor keeps weapons & remaining armor; refill magazines for next round!
                if not self.is_defender(team):
                    self.kit[pid] = False
                for wid in list(AR.owned_weapons(st)):
                    ws = AR.weapon_stats(wid)
                    st.setdefault("mags", {})[wid] = ws["mag"]
                    st.setdefault("reserve", {})[wid] = ws.get("reserve", -1)
                cur_w = st.get("weapon", P.WPN_PISTOL)
                if cur_w not in AR.owned_weapons(st):
                    cur_w = AR.owned_weapons(st)[0]
                st["weapon"] = cur_w
                st["ammo"] = AR.weapon_stats(cur_w)["mag"]

        util_sys = getattr(sim, "utility", None)
        if util_sys is not None:
            util_sys.clear_world()
        # Assign SZ-84 bomb carrier deterministically (rotates across attackers each round)
        if atk_pids:
            carrier = atk_pids[(self.round_num - 1) % len(atk_pids)]
            self.bomb_carrier = carrier
            cst = sim.players[carrier]
            self.bomb_pos = (cst["x"], cst["y"])
        else:
            self.bomb_state = "dropped"
            if self.atk_spawns:
                self.bomb_pos = (float(self.atk_spawns[0][0]), float(self.atk_spawns[0][1]))

    def on_player_killed(self, sim, killer_id, victim_id, weapon_id):
        """Reward killer cash and drop the SZ-84 bomb if the carrier died."""
        if killer_id is not None and killer_id != victim_id:
            kst = sim.players.get(killer_id)
            vst = sim.players.get(victim_id)
            if kst is not None and vst is not None and kst.get("team") != vst.get("team"):
                self.register_player(killer_id)
                reward = KILL_REWARDS.get(weapon_id, 300)
                self.cash[killer_id] = min(MAX_CASH, self.cash[killer_id] + reward)

        if self.action_pid == victim_id:
            self._cancel_action(sim, victim_id)
        self.helmet[victim_id] = False
        self.kit[victim_id] = False

        if self.bomb_state == "carried" and self.bomb_carrier == victim_id:
            vst = sim.players.get(victim_id)
            self.bomb_carrier = None
            self.bomb_state = "dropped"
            self._bomb_drop_ignore_pid = None
            self._bomb_drop_ignore_until = 0
            if vst is not None:
                self.bomb_pos = (float(vst["x"]), float(vst["y"]))
            sim.events.append([P.EV_BOMB, victim_id, BEV_DROPPED, 0,
                               self.bomb_pos[0], self.bomb_pos[1]])

    def drop_bomb(self, sim, pid, bx, by):
        """Voluntarily drop the carried SZ-84 charge at ``(bx, by)`` for a teammate."""
        if self.phase not in ("freeze", "live"):
            return False
        if self.bomb_state != "carried" or self.bomb_carrier != pid:
            return False
        if self.action_pid == pid:
            return False
        self.bomb_carrier = None
        self.bomb_state = "dropped"
        self.bomb_pos = (float(bx), float(by))
        self._bomb_drop_ignore_pid = pid
        self._bomb_drop_ignore_until = sim.tick + 45
        sim.events.append([P.EV_BOMB, pid, BEV_DROPPED, 0, float(bx), float(by)])
        return True

    def handle_interact(self, sim, pid, holding_e):
        """Process hold-[E] planting or defusing for ``pid``. Returns True if movement is locked."""
        if self.phase != "live":
            if self.action_pid == pid:
                self._cancel_action(sim, pid)
            return False
        st = sim.players.get(pid)
        if st is None or st.get("dead"):
            if self.action_pid == pid:
                self._cancel_action(sim, pid)
            return False

        # Cancel if player released [E]
        if not holding_e:
            if self.action_pid == pid:
                self._cancel_action(sim, pid)
            return False

        team = st.get("team", -1)
        t = sim.tick

        # ── Planting (Attacker holding bomb inside Site A or B) ──
        if (self.bomb_state == "carried" and self.bomb_carrier == pid
                and self.is_attacker(team)):
            site = DM.site_at(self.map_rows, st["x"], st["y"])
            if site is not None:
                if self.action_pid != pid or self.action_kind != "plant":
                    self.action_pid = pid
                    self.action_kind = "plant"
                    self.action_start = t
                    self.action_ticks = PLANT_TICKS
                    self.action_prog = 0.0
                    self._next_keypad_tick = t + 16
                    sim.events.append([P.EV_BOMB, pid, BEV_PLANT_START,
                                       0 if site == "A" else 1, st["x"], st["y"]])
                else:
                    elapsed = t - self.action_start
                    self.action_prog = min(1.0, elapsed / float(self.action_ticks))
                    if t >= self._next_keypad_tick and self.action_prog < 0.82:
                        self._next_keypad_tick = t + 24
                        sim.events.append([P.EV_BOMB, pid, BEV_KEYPAD, 0, st["x"], st["y"]])
                    if elapsed >= self.action_ticks:
                        self._finish_plant(sim, pid, site)
                return True

        # ── Defusing (Defender near planted bomb) ──
        if self.bomb_state == "planted" and self.is_defender(team):
            if _dist((st["x"], st["y"]), self.bomb_pos) <= BOMB_DEFUSE_RADIUS:
                if self.action_pid is None or self.action_pid == pid:
                    if self.action_pid != pid or self.action_kind != "defuse":
                        self.action_pid = pid
                        self.action_kind = "defuse"
                        self.action_start = t
                        self.action_ticks = (DEFUSE_KIT_TICKS
                                             if self.kit.get(pid, False)
                                             else DEFUSE_TICKS)
                        self.action_prog = 0.0
                        sim.events.append([P.EV_BOMB, pid, BEV_DEFUSE_START,
                                           1 if self.kit.get(pid, False) else 0,
                                           self.bomb_pos[0], self.bomb_pos[1]])
                    else:
                        elapsed = t - self.action_start
                        self.action_prog = min(1.0, elapsed / float(self.action_ticks))
                        if elapsed >= self.action_ticks:
                            self._finish_defuse(sim, pid)
                    return True

        if self.action_pid == pid:
            self._cancel_action(sim, pid)
        return False

    def _finish_plant(self, sim, pid, site):
        st = sim.players.get(pid)
        if st is None:
            return
        self.bomb_state = "planted"
        self.bomb_carrier = None
        self.bomb_site = site
        # Set bomb slightly in front of planter's feet
        rad = math.radians(st.get("angle", 0.0))
        bx = float(st["x"]) + math.cos(rad) * 16.0
        by = float(st["y"]) + math.sin(rad) * 16.0
        self.bomb_pos = (bx, by)
        self.bomb_planted_at = sim.tick
        self.bomb_explode_at = sim.tick + FUSE_TICKS
        self._next_beep_tick = sim.tick + 48
        self._clear_action()
        self.register_player(pid)
        plants = self.__dict__.setdefault("plants", {})
        plants[pid] = plants.get(pid, 0) + 1
        self.cash[pid] = min(MAX_CASH, self.cash[pid] + PLANT_INDIVIDUAL_BONUS)
        sim.events.append([P.EV_BOMB, pid, BEV_PLANTED,
                           0 if site == "A" else 1, bx, by])

    def _finish_defuse(self, sim, pid):
        self.bomb_state = "defused"
        self._clear_action()
        self.register_player(pid)
        defuses = self.__dict__.setdefault("defuses", {})
        defuses[pid] = defuses.get(pid, 0) + 1
        self.cash[pid] = min(MAX_CASH, self.cash[pid] + DEFUSE_BONUS)
        sim.events.append([P.EV_BOMB, pid, BEV_DEFUSED, 0,
                           self.bomb_pos[0], self.bomb_pos[1]])
        self._end_round(sim, self.defender_team, "CHARGE DEFUSED",
                        "GUARD DISARMED THE SZ-84", planted=True)

    def step(self, sim):
        """Advance round clock, dropped-bomb pickup, bomb fuse, and win checks."""
        t = sim.tick
        # Track carried bomb position live
        if self.bomb_state == "carried":
            cst = sim.players.get(self.bomb_carrier)
            if cst is not None and not cst.get("dead"):
                self.bomb_pos = (float(cst["x"]), float(cst["y"]))
            else:
                self.bomb_carrier = None
                self.bomb_state = "dropped"

        # Dropped bomb auto-pickup by living Attackers
        if self.phase in ("freeze", "live") and self.bomb_state == "dropped":
            for pid, st in sim.players.items():
                if st.get("dead") or not self.is_attacker(st.get("team", -1)):
                    continue
                if (self._bomb_drop_ignore_pid == pid
                        and t < self._bomb_drop_ignore_until):
                    continue
                if _dist((st["x"], st["y"]), self.bomb_pos) <= BOMB_PICKUP_RADIUS:
                    self.bomb_state = "carried"
                    self.bomb_carrier = pid
                    self._bomb_drop_ignore_pid = None
                    self._bomb_drop_ignore_until = 0
                    sim.events.append([P.EV_BOMB, pid, BEV_PICKUP, 0,
                                       st["x"], st["y"]])
                    break

        if self.phase == "freeze":
            if t >= self.phase_until:
                self.phase = "live"
                self.live_start = t
                self.phase_until = t + ROUND_TICKS
            return

        if self.phase == "live":
            # Bomb fuse countdown & accelerating spatial beeps
            if self.bomb_state == "planted":
                left = self.bomb_explode_at - t
                if left <= 0:
                    self._detonate(sim)
                    return
                if t >= self._next_beep_tick:
                    secs_left = left / float(TICK_RATE)
                    gap = (9 if secs_left < 3.0 else
                           15 if secs_left < 7.0 else
                           26 if secs_left < 15.0 else
                           48)
                    self._next_beep_tick = t + gap
                    sim.events.append([P.EV_BOMB, 0, BEV_BEEP,
                                       int(secs_left * 10),
                                       self.bomb_pos[0], self.bomb_pos[1]])

            # Count living players per side
            atk_all = [p for p, s in sim.players.items() if self.is_attacker(s.get("team", -1))]
            dfn_all = [p for p, s in sim.players.items() if self.is_defender(s.get("team", -1))]
            atk_alive = [p for p in atk_all if not sim.players[p].get("dead")]
            dfn_alive = [p for p in dfn_all if not sim.players[p].get("dead")]

            # Elimination checks (only when both sides actually have players seated)
            if atk_all and dfn_all:
                if not dfn_alive:
                    self._end_round(sim, self.attacker_team, "GUARD ELIMINATED",
                                    "INSURGENTS TAKE THE ROUND",
                                    planted=(self.bomb_state == "planted"))
                    return
                if not atk_alive and self.bomb_state != "planted":
                    self._end_round(sim, self.defender_team, "INSURGENTS ELIMINATED",
                                    "GUARD HOLDS THE SECTOR", planted=False)
                    return

            # 3-minute round clock expiry (only when bomb is NOT planted):
            # Team with MORE players alive wins; equal alive (e.g. 1v1) = DRAW!
            if self.bomb_state != "planted" and t >= self.phase_until:
                n_atk, n_dfn = len(atk_alive), len(dfn_alive)
                if n_atk > n_dfn:
                    self._end_round(sim, self.attacker_team, "TIME EXPIRED",
                                    "INSURGENTS WIN (%d VS %d ALIVE)" % (n_atk, n_dfn),
                                    planted=False)
                elif n_dfn > n_atk:
                    self._end_round(sim, self.defender_team, "TIME EXPIRED",
                                    "GUARD WINS (%d VS %d ALIVE)" % (n_dfn, n_atk),
                                    planted=False)
                else:
                    self._end_round(sim, -1, "ROUND DRAW",
                                    "TIME EXPIRED  ·  %d VS %d ALIVE" % (n_atk, n_dfn),
                                    planted=False)
                return
            return

        if self.phase == "round_end":
            if t >= self.phase_until:
                self.round_num += 1
                halftime = (self.round_num == self.half_rounds + 1)
                if halftime:
                    # Swap Attackers & Defenders cleanly + Pistol Round reset
                    self.attacker_team = 0 if self.attacker_team == 1 else 1
                    self.loss_streak = {0: 0, 1: 0}
                    sim.events.append([P.EV_BOMB, 0, BEV_HALFTIME, 0, 0.0, 0.0])
                self.start_round(sim, t, reset_economy=halftime)
            return

        if self.phase == "match_over":
            if t >= self.phase_until and not getattr(sim, "auto_restart", True):
                # Host-owned expiry (see ArenaSim.auto_restart): park here so
                # the screen can resolve map votes/rematch instead of this
                # rules object blindly starting a fresh FT5 on the old map.
                sim.intermission_expired = True
                return
            if t >= self.phase_until:
                # Start a fresh First-to-5 match
                self.round_num = 1
                self.attacker_team = 1
                self.round_scores = {0: 0, 1: 0}
                self.loss_streak = {0: 0, 1: 0}
                self.match_winner_team = None
                sim.rules.reset_round(t)
                sim.finished = False
                self.start_round(sim, t, reset_economy=True)

    def _detonate(self, sim):
        self.bomb_state = "exploded"
        self._clear_action()
        sim._state_dirty = True
        bx, by = self.bomb_pos
        sim.events.append([P.EV_BOMB, 0, BEV_EXPLODED, 0, bx, by])
        # Blast damages/kills anyone inside the detonation radius
        for pid, st in list(sim.players.items()):
            if st.get("dead"):
                continue
            d = _dist((st["x"], st["y"]), (bx, by))
            if d <= BOMB_BLAST_RADIUS:
                frac = max(0.25, 1.0 - d / BOMB_BLAST_RADIUS)
                dmg = int(round(260.0 * frac))
                sim.damage(pid, dmg, killer_id=None)
        self._end_round(sim, self.attacker_team, "CHARGE DETONATED",
                        "SITE %s DESTROYED" % (self.bomb_site or "TARGET"),
                        planted=True)

    def _end_round(self, sim, win_team, banner, sub, planted=False):
        t = sim.tick
        self._clear_action()
        self.last_banner = banner
        self.last_sub = sub
        self.last_win_team = win_team

        if win_team == -1:
            # Draw: no team gets a round point; both sides receive draw cash
            for pid in sim.players:
                self.register_player(pid)
                self.cash[pid] = min(MAX_CASH, self.cash[pid] + DRAW_REWARD)
            sim.events.append([P.EV_BOMB, 0, BEV_ROUND_DRAW, 0, 0.0, 0.0])
        else:
            lose_team = 0 if win_team == 1 else 1
            self.round_scores[win_team] = self.round_scores.get(win_team, 0) + 1
            self.loss_streak[win_team] = 0
            self.loss_streak[lose_team] = min(4, self.loss_streak.get(lose_team, 0) + 1)
            loss_pay = loss_reward_for_streak(self.loss_streak[lose_team])
            for pid, st in sim.players.items():
                self.register_player(pid)
                tm = st.get("team", -1)
                if tm == win_team:
                    pay = WIN_REWARD
                else:
                    pay = loss_pay + (PLANT_TEAM_LOSS_BONUS if (planted and tm == self.attacker_team) else 0)
                self.cash[pid] = min(MAX_CASH, self.cash[pid] + pay)
            sim.events.append([P.EV_BOMB, win_team, BEV_ROUND_WIN, 0, 0.0, 0.0])

        # Check First-to-5 Match Victory
        if win_team in (0, 1) and self.round_scores[win_team] >= self.win_rounds:
            self.phase = "match_over"
            self.phase_start = t
            self.phase_until = t + MATCH_END_TICKS
            self.match_winner_team = win_team
            sim.finished = True
            # Mark a representative winner player id for payout compatibility
            winners = [p for p, s in sim.players.items() if s.get("team") == win_team]
            sim.rules.winner = winners[0] if winners else 0
            sim.rules.phase = "intermission"
        else:
            self.phase = "round_end"
            self.phase_start = t
            self.phase_until = t + ROUND_END_TICKS

    def clock_ticks(self, tick):
        """Remaining clock ticks for the top HUD (freeze / 3:00 round / 40s bomb)."""
        if self.phase == "freeze":
            return max(0, self.phase_until - tick)
        if self.phase == "live":
            if self.bomb_state == "planted":
                return max(0, self.bomb_explode_at - tick)
            return max(0, self.phase_until - tick)
        return max(0, self.phase_until - tick)

    def to_wire(self, sim):
        """Compact, JSON-safe dict embedded under ``match_state()['defusal']``."""
        t = sim.tick
        alive_counts = {0: 0, 1: 0}
        for st in sim.players.values():
            tm = st.get("team", -1)
            if tm in alive_counts and not st.get("dead"):
                alive_counts[tm] += 1
        return {
            "r": self.round_num,
            "win_r": self.win_rounds,
            "half_r": self.half_rounds,
            "pistol": 1 if self.is_pistol_round() else 0,
            "atk": self.attacker_team,
            "phase": self.phase,
            "clk": self.clock_ticks(t),
            "rs": {"0": self.round_scores[0], "1": self.round_scores[1]},
            "ls": {"0": int(self.loss_streak.get(0, 0)), "1": int(self.loss_streak.get(1, 0))},
            "alive": {"0": alive_counts[0], "1": alive_counts[1]},
            "bs": self.bomb_state,
            "bc": -1 if self.bomb_carrier is None else int(self.bomb_carrier),
            "bx": round(float(self.bomb_pos[0]), 1),
            "by": round(float(self.bomb_pos[1]), 1),
            "site": self.bomb_site,
            "fuse": max(0, self.bomb_explode_at - t) if self.bomb_state == "planted" else 0,
            "act_p": -1 if self.action_pid is None else int(self.action_pid),
            "act_k": self.action_kind,
            "act_u": round(float(self.action_prog), 3),
            "buy": 1 if (self.phase == "freeze"
                         or (self.phase == "live" and t - self.live_start <= BUY_GRACE_TICKS)) else 0,
            "cash": {str(p): int(v) for p, v in self.cash.items()},
            "plants": {str(p): int(v) for p, v in
                       getattr(self, "plants", {}).items() if v},
            "defuses": {str(p): int(v) for p, v in
                        getattr(self, "defuses", {}).items() if v},
            "helm": [int(p) for p, v in self.helmet.items() if v],
            "kit": [int(p) for p, v in self.kit.items() if v],
            "bnr": self.last_banner,
            "sub": self.last_sub,
            "wt": int(self.last_win_team),
        }
