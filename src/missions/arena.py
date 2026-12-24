"""Multiplayer arena rules, weapons, hitscan, prediction, and simulation.

Map layouts and anchored prop colliders live in ``missions.arena_maps`` and
are re-exported here so all existing callers keep their exact import surface.

The module holds no drawing code: it is the authoritative rules, and the
host must be able to run a whole match headlessly for tests.
"""

import math
from collections import deque

import pygame

from core import appearance
from core.config import TILE_SIZE
from missions import defusal as DF
from missions import arena_utility as AU
from missions.arena_bots import BOT_ID_BASE, BotDirector, is_bot_id
from missions.arena_utility import (
    MAX_UTILITY_CARRY,
    UEV_FLASH_BURST,
    UEV_FLASH_HIT,
    UEV_MOLOTOV_BURN,
    UEV_SMOKE_BLOOM,
    UEV_THROW,
    UTIL_FLASH,
    UTIL_IDS,
    UTIL_MOLOTOV,
    UTIL_NAMES,
    UTIL_SMOKE,
    UtilitySystem,
    smoke_blocks_segment,
)
from missions.arena_maps import (
    ARENA_CROSSFIRE,
    ARENA_FALLOW,
    ARENA_FOUNDRY,
    ARENA_MARBLE,
    ARENA_MAPS,
    ARENA_MAX_PLAYERS,
    ARENA_NORTH_CUSTOMS,
    ARENA_PRESS_HOUSE,
    ARENA_YARD,
    ARENAS,
    CANOPY_TILES,
    CANOPY_Y_3D,
    COVER_H_3D,
    DEFUSAL_MAP_KEYS,
    DEFUSAL_MAPS,
    K_3D,
    MAP_PROPS,
    MAP_SUBTITLES,
    MAP_TITLES,
    OUTER_WALL_H_3D,
    PASSABLE_TILES,
    PICKUP_TILES,
    SOLID_TILES,
    SPAWN_TILES,
    WALL_H_3D,
    WINDOW_HEAD_H_3D,
    WINDOW_SILL_H_3D,
    WINDOW_TILES,
    build_canopies,
    build_cover,
    build_move_walls,
    build_prop_rects,
    build_walls,
    build_windows,
    is_canonical_map,
    map_size,
    map_title,
    maps_for_mode,
    max_players,
    pickups,
    prop_boxes_3d,
    props_for,
    spawn_points,
)
from net import protocol as P

# Direct-3D combat metrics (shared with ui/arena_view3d.py).
EYE_H_3D = 1.48
MOVE_3D_MUL = 0.45      # 5.0/8.2 px/tick -> 3.38/5.54 m/s (matches M6 yard3d)
ADS_MOVE_MUL = 0.60
HEADSHOT_MUL = 1.45
LEGSHOT_MUL = 0.85

# ── Match rules ──
# Two modes over one rule set. TEAM_DEATHMATCH is the default because a
# shared objective makes two strangers talk to each other, which is the
# whole point of running a match; FREE_FOR_ALL stays because it is the
# fastest way to test a build with a friend.
MODE_FFA = "FFA"
MODE_TDM = "TDM"
MODE_DEFUSAL = "DEFUSAL"
MODES = (MODE_FFA, MODE_TDM, MODE_DEFUSAL)

TEAM_IPA = 0        # the state you are fighting for
TEAM_KRAP = 1
TEAM_NONE = -1      # FFA: nobody is on a side
TEAM_NAMES = {TEAM_IPA: "IPA", TEAM_KRAP: "KRAP"}

SCORE_LIMIT = 15
TDM_SCORE_LIMIT = 25
DEFUSAL_SCORE_LIMIT = 5


def score_limit_for(mode):
    """Default first-to target per mode (TDM runs longest).

    Defusal is first-to-5 ROUNDS, not first-to-15 kills: the same number
    seeds both Deathmatch's limit and DefusalRules(win_rounds=...), so
    returning the FFA default here silently made a Defusal match FT15.
    """
    if mode == MODE_DEFUSAL:
        return DEFUSAL_SCORE_LIMIT
    return TDM_SCORE_LIMIT if mode == MODE_TDM else SCORE_LIMIT


# Respawn delay. This was 30 ticks (0.5 s), which is not a death at all: you
# were dimmed for half a second and then standing again, so the match had no
# dead state to react to and nothing for a countdown to count down. Three
# seconds is the shortest delay that still lets a kill read as a loss -- long
# enough to see who got you and where the enemy pressure was, short enough
# that dying does not stall a fight. One constant, if it ever wants tuning.
RESPAWN_TICKS = 60 * 3        # 3 s
SPAWN_PROTECT_TICKS = 45      # 0.75 s of protection after spawning
# A round has to end somehow. Without a clock the leader simply refuses to
# die and the match never resolves, which is the most reliable way to make a
# session feel like nothing happened.
ROUND_TICKS = 60 * 300        # 5 minutes
OVERTIME_TICKS = 60 * 60      # 60 s sudden-death overtime on tied timeouts
INTERMISSION_TICKS = 60 * 14  # 14 s between rounds: map vote + dossier review
# Pickups come back, or one fight drains the map and the rest of the match
# is fought at 10 HP with nothing left to pick up.
PICKUP_RESPAWN_TICKS = 60 * 12
DROP_LIFETIME_TICKS = 60 * 15
MAX_DROPPED_PICKUPS = 8
DEFUSAL_MAX_DROPPED_PICKUPS = 24
DROP_REGRAB_TICKS = 40        # 0.67 s walk-over grace for the player who dropped it
WEAPON_SWAP_RADIUS = 56.0     # sim px (~1.4 m) reach for [E] floor weapon swap
ASSIST_WINDOW_TICKS = 60 * 5
ASSIST_MIN_DAMAGE = 30
STREAK_MILESTONES = (3, 5, 7)

# Pickup event feedback codes carried in EV_PICKUP slot c.
PK_EQUIPPED = 0
PK_STOWED = 1
PK_REFILL = 2
PK_HEALTH = 3
PK_ARMOUR = 4
PK_LOOT_DROP = 5
PK_DROPPED = 6
PK_SWAPPED = 7

MAX_HP = 100
MAX_ARMOUR = 100
PICKUP_RADIUS = 26.0
# The same delay in seconds, for the only consumer that thinks in wall time:
# the client-side respawn countdown plate. Derived rather than restated so the
# countdown cannot disagree with the rule that started it.
RESPAWN_SECONDS = RESPAWN_TICKS / float(P.TICK_RATE)
# Two spawn points closer than this count as the same spot, so two teammates
# are never dropped on top of each other.
SPAWN_CLEAR_PX = 96.0

# ── Round payout ────────────────────────────────────────────────────────
# Acaribucks come from results and from nothing else. There is no
# participation drip and no playtime trickle, so a round you never contested
# pays nothing and a round you took pays for itself. PAYOUT_BASE is the single
# constant to raise if a scoreless round turns out to feel like a punishment
# rather than a lost fight.
PAYOUT_KILL = 3
PAYOUT_WIN = 25
PAYOUT_PLACE = (12, 8, 5, 3)   # 1st..4th, nothing beyond
PAYOUT_MAX = 100               # per round, whatever the arithmetic says
PAYOUT_BASE = 0


def _published_int(value, lo, hi):
    """An integer read off the host's board, coerced and bounded.

    Bounds rather than validation: a board that claims 10^9 kills is either a
    bug or a lie, and in neither case should it multiply into currency.
    """
    try:
        if isinstance(value, bool):
            return lo
        n = int(value)
    except (TypeError, ValueError):
        return lo
    return max(lo, min(hi, n))


def _team_of(teams, player_id):
    """Which side a slot is on, per a published table. None when unknown."""
    try:
        team = int((teams or {}).get(str(player_id)))
    except (TypeError, ValueError, AttributeError):
        return None
    return team if team in (TEAM_IPA, TEAM_KRAP) else None


def _score_of(team_scores, team):
    try:
        return _published_int((team_scores or {}).get(str(team)), 0, 10 ** 6)
    except (TypeError, ValueError, AttributeError):
        return 0


def payout_breakdown(mode, scoreboard, winner, my_id, teams, team_scores,
                     score_limit=SCORE_LIMIT):
    """What one participant earned this round, itemised.

    Same arithmetic as the legacy compute_payout tuple (which delegates
    here) so the ledger can itemise a result without recomputing - or
    disagreeing with - what was actually banked.

    Derived from the host's authoritative numbers, but LOCALLY by each
    participant, and that split is the point. This architecture has no trusted
    server, so if the host announced "you earned 40" then a hostile host could
    send its opponents zero. Every figure here instead comes off the same
    published board that decides the score, so the only party that can set
    your earnings is the one already deciding who shot whom. Kills in
    particular are host-owned, which is what stops a client from inflating its
    own by simply never decrementing local ammo.

    Never raises. A payout that throws would take the round-end card down with
    it, and losing the card is worse than losing the money.
    """
    zero = {"amount": 0, "kills": 0, "place": 0, "won": False,
            "base": 0, "kill_pay": 0, "win_pay": 0, "place_pay": 0}
    try:
        my_id = int(my_id)
    except (TypeError, ValueError):
        return dict(zero)
    try:
        # Kill clamp: FFA/TDM kills are bounded by the first-to target, as
        # always. Defusal's score_limit is ROUNDS (5), and a match-long kill
        # total clamped to it would throw away most of the kill payout, so
        # Defusal gets a match-plausible cap instead. PAYOUT_MAX still bounds
        # the money either way.
        kill_cap = 200 if mode == MODE_DEFUSAL else max(0, int(score_limit))
        kills = 0
        place = 0
        found = False
        for index, row in enumerate(scoreboard or ()):
            try:
                pid = int(row[0])
            except (TypeError, ValueError, IndexError):
                continue
            if pid == my_id:
                found = True
                kills = _published_int(row[1] if len(row) > 1 else 0,
                                       0, kill_cap)
                place = index
                break
        if not found:
            # Seated after the round started, or never registered at all.
            return dict(zero)

        won = False
        if mode in (MODE_TDM, MODE_DEFUSAL):
            mine = _team_of(teams, my_id)
            if mine is None:
                place = 0
            else:
                theirs = TEAM_KRAP if mine == TEAM_IPA else TEAM_IPA
                my_score = _score_of(team_scores, mine)
                their_score = _score_of(team_scores, theirs)
                if winner is not None:
                    # Winner is a player id even in team play, so the side has
                    # to be looked up rather than compared directly.
                    won = _team_of(teams, winner) == mine
                else:
                    # Clock timeout: the higher side took the round.
                    won = my_score > their_score
                # Two teammates must not both be told they finished 1st, so
                # placement counts sides, not players.
                place = 0 if my_score >= their_score else 1
        else:
            won = (winner is not None and int(winner) == my_id)

        kill_pay = PAYOUT_KILL * kills
        win_pay = PAYOUT_WIN if won else 0
        # Placement only pays when the round was contested. Without the kills
        # guard, simply sitting in a four-player match would bank 3 per round
        # forever, which is the playtime trickle this economy is meant to
        # exclude -- and it would be the cheapest thing in the shop to farm.
        place_pay = PAYOUT_PLACE[place] if (kills > 0 and place < len(PAYOUT_PLACE)) else 0
        amount = min(PAYOUT_MAX, PAYOUT_BASE + kill_pay + win_pay + place_pay)
        return {"amount": amount, "kills": kills, "place": place,
                "won": bool(won), "base": PAYOUT_BASE, "kill_pay": kill_pay,
                "win_pay": win_pay, "place_pay": place_pay}
    except Exception:
        return dict(zero)


def compute_payout(mode, scoreboard, winner, my_id, teams, team_scores,
                   score_limit=SCORE_LIMIT):
    """Legacy (amount, kills, place, won) tuple. Delegates to
    payout_breakdown so the banked figure and the ledger can never diverge."""
    b = payout_breakdown(mode, scoreboard, winner, my_id, teams, team_scores,
                         score_limit)
    return (b["amount"], b["kills"], b["place"], b["won"])


def _dist(a, b):
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


def _has_wall_los(a, b, walls):
    """True when no full wall blocks the 2D sightline from ``a`` to ``b``."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    dist = math.hypot(dx, dy)
    if dist < 1e-3:
        return True
    ux, uy = dx / dist, dy / dist
    for w in walls:
        t = _ray_rect(a[0], a[1], ux, uy, w)
        if t is not None and t < dist - 8.0:
            return False
    return True


class Deathmatch(object):
    """Authoritative free-for-all rules. Host only.

    Holds the scoreboard and respawn timers and decides who is alive.
    Clients never run this -- they are told the outcome in snapshots -- so
    there is exactly one authority and no way to argue about a kill.
    """

    def __init__(self, map_rows, score_limit=SCORE_LIMIT, mode=MODE_FFA):
        self.map_rows = map_rows
        self.walls = build_walls(map_rows)
        self.spawns = spawn_points(map_rows)
        self.score_limit = int(score_limit)
        self.mode = mode if mode in MODES else MODE_FFA
        self.kills = {}          # player_id -> kills
        self.deaths = {}         # player_id -> deaths
        self.assists = {}        # player_id -> assists
        self.streaks = {}        # player_id -> active unbroken kill streak
        # Match-scoped telemetry for postmatch commendations. Deliberately
        # NOT cleared by reset_round (unlike the per-round board above): a
        # best streak / headshot count is a match record, not a round one.
        self.headshot_kills = {}  # player_id -> killing-blow headshots
        self.best_streaks = {}    # player_id -> longest unbroken streak
        self.damage_dealt = {}    # player_id -> HP actually removed
        self.suspended = set()   # disconnected IDs temporarily held for rejoin
        self.respawn = {}        # player_id -> tick at which they return
        self.spawned_at = {}     # player_id -> tick they spawned on
        self.teams = {}          # player_id -> TEAM_*
        # Slots whose player CHOSE their side. Auto-balance fills around these
        # and never moves them; see claim_team().
        self.claims = set()
        self.winner = None
        self.round = 1
        self.phase = "live"      # "live" | "overtime" | "intermission" | "over"
        self.phase_until = 0
        self._positions = {}     # player_id -> last known (x, y)
        self._last_death = {}    # player_id -> last death (x, y)
        self._damage_log = {}    # victim_id -> {attacker_id: [last_tick, dmg]}

    def register(self, player_id):
        self.kills.setdefault(player_id, 0)
        self.deaths.setdefault(player_id, 0)
        self.assists.setdefault(player_id, 0)
        self.streaks.setdefault(player_id, 0)
        self.headshot_kills.setdefault(player_id, 0)
        self.best_streaks.setdefault(player_id, 0)
        self.damage_dealt.setdefault(player_id, 0)

    def team_of(self, player_id):
        """The side a player is on, or TEAM_NONE in free-for-all."""
        if self.mode == MODE_FFA:
            return TEAM_NONE
        return self.teams.get(player_id, TEAM_NONE)

    def team_score(self, team):
        """Kills banked by one side."""
        return sum(k for p, k in self.kills.items()
                   if self.team_of(p) == team)

    def balance_teams(self):
        """Put the next player on the smaller side.

        Balance on JOIN rather than at match start: players arrive one at a
        time, so a fixed assignment leaves one side permanently short.
        """
        if self.mode == MODE_FFA:
            return TEAM_NONE
        n_ipa = sum(1 for p in self.teams if self.teams[p] == TEAM_IPA)
        n_krap = sum(1 for p in self.teams if self.teams[p] == TEAM_KRAP)
        return TEAM_IPA if n_ipa <= n_krap else TEAM_KRAP

    def claim_team(self, player_id, team):
        """Seat ``player_id`` on ``team`` because they asked for it. -> bool.

        This exists because auto-balance alone cannot answer the question
        "which side is my friend on". A claim is sticky: rebalance() refills the
        seats around it but never moves somebody off a side they chose. An
        auto-balance that could reassign you after you picked would just be the
        original problem with an extra click.

        Deliberately NOT capped. Refusing a claim because a side is "too full"
        produces the exact failure this feature exists to remove -- you click
        KRAP, nothing happens, and no amount of UI explains why. If friends
        stack four-deep on one side, that is them choosing it, the lobby shows
        the numbers, and the host can move someone.
        """
        if self.mode not in (MODE_TDM, MODE_DEFUSAL):
            return False
        # `isinstance(True, int)` is True in Python, so a bool has to be refused
        # by name or team "True" silently means TEAM_KRAP. The protocol layer
        # already rejects it; this is the same rule at the second door, because
        # rebalance() and the local host's own pick arrive without a parser.
        if isinstance(team, bool) or team not in (TEAM_IPA, TEAM_KRAP):
            return False
        try:
            player_id = int(player_id)
        except (TypeError, ValueError):
            return False
        self.teams[player_id] = team
        self.claims.add(player_id)
        return True

    def release_team(self, player_id):
        """Hand a slot back to auto-balance. Used when a player leaves."""
        self.claims.discard(player_id)

    def rebalance(self):
        """Re-deal the UNCLAIMED seats so the sides come out even.

        Host action. Claims are left exactly where they are, which is what makes
        it safe to press after two friends have already grouped: it fixes the
        other four rather than undoing the pair.
        """
        if self.mode not in (MODE_TDM, MODE_DEFUSAL):
            return
        counts = {TEAM_IPA: 0, TEAM_KRAP: 0}
        for pid in self.teams:
            if pid in self.claims and self.teams[pid] in counts:
                counts[self.teams[pid]] += 1
        for pid in sorted(self.teams):
            if pid in self.claims:
                continue
            target = (TEAM_IPA if counts[TEAM_IPA] <= counts[TEAM_KRAP]
                      else TEAM_KRAP)
            self.teams[pid] = target
            counts[target] += 1

    def team_counts(self):
        """{TEAM_*: players on that side}. Empty in free-for-all."""
        if self.mode not in (MODE_TDM, MODE_DEFUSAL):
            return {}
        return {team: sum(1 for p in self.teams if self.teams[p] == team)
                for team in (TEAM_IPA, TEAM_KRAP)}

    def alive(self, player_id, tick):
        """True unless this player is mid-respawn."""
        return tick >= self.respawn.get(player_id, 0)

    def note_position(self, player_id, pos):
        """Record where the host last simulated this player.

        Used only to choose a spawn point away from the living enemy, so a
        stale value costs nothing.
        """
        self._positions[player_id] = pos

    def spawn_position(self, player_id, tick):
        """Pick a spawn point out of enemy LOS and far from living threats.

        Prioritises: (1) unoccupied by allies, (2) zero direct line-of-sight
        from any living opponent, (3) distance from nearest threat, and
        (4) mild anti-revenge bias away from the spot where this player just
        died. With nobody alive, falls back to deterministic round-robin.
        """
        pts = self.spawns or [(TILE_SIZE, TILE_SIZE)]
        mine = self.team_of(player_id)
        live = [p for p in self.kills
                if p != player_id and p not in self.suspended
                and self.alive(p, tick)]
        threats = [p for p in live
                   if self.mode == MODE_FFA or self.team_of(p) != mine]
        blockers = [p for p in live if p not in threats]
        if not live:
            return pts[player_id % len(pts)]
        last_death = self._last_death.get(player_id)
        best, best_score = pts[0], None
        for pt in pts:
            if any(_dist(pt, self._positions.get(p, (-9999, -9999)))
                   < SPAWN_CLEAR_PX for p in blockers
                   if p in self._positions):
                continue
            threat_pts = [self._positions[p] for p in threats
                          if p in self._positions]
            if threat_pts:
                exposed = any(_has_wall_los(pt, tp, self.walls)
                              for tp in threat_pts)
                min_d = min(_dist(pt, tp) for tp in threat_pts)
            else:
                exposed = False
                min_d = 9999.0
            death_bonus = (min(220.0, _dist(pt, last_death)) * 0.25
                           if last_death is not None else 0.0)
            score = (0 if exposed else 1, min_d + death_bonus)
            if best_score is None or score > best_score:
                best, best_score = pt, score
        if best_score is None:
            return pts[player_id % len(pts)]
        return best

    def respawn_at(self, player_id, tick):
        """Place a player at a safe spawn and start their protection."""
        pos = self.spawn_position(player_id, tick)
        self.note_position(player_id, pos)
        self.spawned_at[player_id] = tick
        return pos

    def cancel_protection(self, player_id):
        """Drop remaining spawn protection as soon as the player opens fire."""
        self.spawned_at.pop(player_id, None)

    def record_damage(self, attacker_id, victim_id, amount, tick):
        """Track recent damage dealers for assist attribution."""
        if attacker_id is None or attacker_id == victim_id or amount <= 0:
            return
        log = self._damage_log.setdefault(victim_id, {})
        prev = log.get(attacker_id)
        if prev is not None and tick - prev[0] <= ASSIST_WINDOW_TICKS:
            prev[0] = tick
            prev[1] += int(amount)
        else:
            log[attacker_id] = [tick, int(amount)]

    def collect_assists(self, killer_id, victim_id, tick):
        """Credit and return attacker ids who assisted this kill."""
        log = self._damage_log.pop(victim_id, None) or {}
        out = []
        k_team = self.team_of(killer_id)
        for aid, (last_t, dmg) in log.items():
            if aid == killer_id or aid == victim_id:
                continue
            if tick - last_t > ASSIST_WINDOW_TICKS or dmg < ASSIST_MIN_DAMAGE:
                continue
            if self.mode == MODE_TDM and k_team != TEAM_NONE \
                    and self.team_of(aid) != k_team:
                continue
            self.register(aid)
            self.assists[aid] = self.assists.get(aid, 0) + 1
            out.append(aid)
        return out

    def kill(self, killer_id, victim_id, tick, headshot=False):
        """Record a kill. Returns True if it ended the round.

        ``headshot`` marks a killing-blow headshot (set by ArenaSim._shoot
        via damage()); only a credited kill counts it - suicides and
        friendly fire return before the telemetry below, as they should.
        """
        if victim_id == killer_id:
            self.streaks[victim_id] = 0
            self._damage_log.pop(victim_id, None)
            return False            # no suicide points
        self.register(killer_id)
        self.register(victim_id)
        if victim_id in self._positions:
            self._last_death[victim_id] = self._positions[victim_id]
        mine, theirs = self.team_of(killer_id), self.team_of(victim_id)
        # Friendly fire kills the victim but credits nobody.
        if self.mode in (MODE_TDM, MODE_DEFUSAL) and mine != TEAM_NONE and mine == theirs:
            self.deaths[victim_id] = self.deaths.get(victim_id, 0) + 1
            self.respawn[victim_id] = tick + RESPAWN_TICKS
            self.streaks[victim_id] = 0
            self._damage_log.pop(victim_id, None)
            return False
        self.kills[killer_id] = self.kills.get(killer_id, 0) + 1
        self.deaths[victim_id] = self.deaths.get(victim_id, 0) + 1
        self.respawn[victim_id] = tick + RESPAWN_TICKS
        self.streaks[killer_id] = self.streaks.get(killer_id, 0) + 1
        self.streaks[victim_id] = 0
        if headshot:
            hs = self.__dict__.setdefault("headshot_kills", {})
            hs[killer_id] = hs.get(killer_id, 0) + 1
        best = self.__dict__.setdefault("best_streaks", {})
        if self.streaks[killer_id] > best.get(killer_id, 0):
            best[killer_id] = self.streaks[killer_id]
        if self.mode == MODE_DEFUSAL:
            return False
        if self.phase == "overtime":
            if self.mode == MODE_TDM:
                if mine != TEAM_NONE:
                    self.winner = killer_id
                    return True
            else:
                board = self.scoreboard()
                if len(board) <= 1 or board[0][1] > board[1][1]:
                    self.winner = board[0][0]
                    return True
            return False
        if self.mode == MODE_TDM:
            if mine != TEAM_NONE and self.team_score(mine) >= self.score_limit:
                self.winner = killer_id
                return True
            return False
        if self.kills[killer_id] >= self.score_limit:
            self.winner = killer_id
            return True
        return False

    def scoreboard(self):
        """[(player_id, kills, deaths)] best first."""
        rows = [(p, k, self.deaths.get(p, 0)) for p, k in self.kills.items()]
        rows.sort(key=lambda r: (-r[1], r[2], r[0]))
        return rows

    def protection_flag(self, player_id, tick):
        """F_INVULNERABLE while freshly spawned, else 0."""
        born = self.spawned_at.get(player_id)
        if born is not None and tick - born < SPAWN_PROTECT_TICKS:
            return P.F_INVULNERABLE
        return 0

    # ── round flow ──

    def team_winner(self):
        """Which side reached the score limit, or None."""
        if self.mode not in (MODE_TDM, MODE_DEFUSAL):
            return None
        for team in (TEAM_IPA, TEAM_KRAP):
            if self.team_score(team) >= self.score_limit:
                return team
        return None

    def round_over(self):
        """True once somebody has won the round."""
        return self.winner is not None

    def start_overtime(self, tick):
        """Enter sudden-death overtime on a tied clock expiry."""
        self.phase = "overtime"
        self.phase_until = tick + OVERTIME_TICKS

    def start_intermission(self, tick):
        """Close the round and start the intermission clock."""
        self.phase = "intermission"
        self.phase_until = tick + INTERMISSION_TICKS

    def reset_round(self, tick):
        """Clear the board for the next round."""
        self.round += 1
        self.kills = {}
        self.deaths = {}
        self.assists = {}
        self.streaks = {}
        self._damage_log = {}
        self._last_death = {}
        self.respawn = {}
        self.winner = None
        self.phase = "live"
        self.phase_until = 0

# ── Weapons ─────────────────────────────────────────────────────────────
# Four distinct combat roles. Pistol is always carried with infinite reserve;
# pickup weapons arrive loaded plus finite spare reserves (``reserve`` /
# ``max_reserve``) so map control and corpse looting stay meaningful.
WEAPONS = {
    P.WPN_PISTOL: {
        "name": "PISTOL", "damage": 16, "pellets": 1, "cooldown": 11,
        "mag": 12, "reload": 44, "range": 2000.0, "spread": 1.1,
        "reserve": -1, "max_reserve": -1,
        "move_mul": 1.0, "kick": 18.0, "shake": 16,
        "sound": "gunshot", "semi": True,
    },
    P.WPN_OS12: {
        # Mid/long-range full-auto assault rifle: tight cone, long reach,
        # heavier strafe commitment.
        "name": "OS-12", "damage": 17, "pellets": 1, "cooldown": 8,
        "mag": 25, "reload": 84, "range": 3000.0, "spread": 0.8,
        "reserve": 75, "max_reserve": 100,
        "move_mul": 0.90, "kick": 26.0, "shake": 24,
        "sound": "gunshot_rifle",
    },
    P.WPN_K9: {
        # High-cadence suppressed CQB SMG: fast strafe and reload, shreds up
        # close, outranged by the OS-12 down long lanes.
        "name": "K-9", "damage": 12, "pellets": 1, "cooldown": 5,
        "mag": 30, "reload": 58, "range": 1800.0, "spread": 1.85,
        "reserve": 90, "max_reserve": 120,
        "move_mul": 0.98, "kick": 12.0, "shake": 10,
        "sound": "gunshot_suppressed",
    },
    P.WPN_SHOTGUN: {
        # Fallow 12 pump shotgun: lethal 96-dmg tight-core point-blank burst,
        # punishing if you miss or get caught in the open.
        "name": "FALLOW 12", "damage": 12, "pellets": 8, "cooldown": 42,
        "mag": 6, "reload": 112, "range": 1100.0, "spread": 6.2,
        "reserve": 18, "max_reserve": 24,
        "move_mul": 0.88, "kick": 34.0, "shake": 30,
        "sound": "shotgun_blast",
    },
    P.WPN_SUPP_PISTOL: {
        # Quiet tactical upgrade for Pistol Rounds: tighter cone, higher punch.
        "name": "SUPPRESSED 9MM", "damage": 19, "pellets": 1, "cooldown": 11,
        "mag": 12, "reload": 44, "range": 2200.0, "spread": 0.65,
        "reserve": 48, "max_reserve": 60,
        "move_mul": 1.0, "kick": 13.0, "shake": 11,
        "sound": "gunshot_suppressed", "semi": True,
    },
    P.WPN_KG74U: {
        # Compact 5.45 carbine: crisp rate of fire & agile movement speed.
        "name": "KG-74U", "damage": 15, "pellets": 1, "cooldown": 7,
        "mag": 30, "reload": 74, "range": 2600.0, "spread": 1.15,
        "reserve": 90, "max_reserve": 120,
        "move_mul": 0.94, "kick": 24.0, "shake": 20,
        "sound": "gunshot_rifle",
    },
    P.WPN_AKM: {
        # Heavy 7.62 Guard rifle: punishing per-shot punch & crisp 3-tap headshots.
        "name": "GUARD AK", "damage": 24, "pellets": 1, "cooldown": 10,
        "mag": 30, "reload": 88, "range": 3200.0, "spread": 1.10,
        "reserve": 90, "max_reserve": 120,
        "move_mul": 0.86, "kick": 36.0, "shake": 30,
        "sound": "gunshot_rifle",
    },
    P.WPN_SNIPER: {
        # Suppressed bolt-action sniper: massive body/head damage, scoped ADS.
        "name": "BOLT SNIPER", "damage": 68, "pellets": 1, "cooldown": 66,
        "mag": 5, "reload": 118, "range": 4200.0, "spread": 0.25,
        "reserve": 15, "max_reserve": 20,
        "move_mul": 0.84, "kick": 44.0, "shake": 34,
        "sound": "gunshot_rifle", "semi": True,
    },
    P.WPN_LMG: {
        # Field LMG: 100-round suppressive workhorse (heavier kick & slower move).
        "name": "FIELD LMG", "damage": 16, "pellets": 1, "cooldown": 7,
        "mag": 100, "reload": 168, "range": 3000.0, "spread": 2.05,
        "reserve": 200, "max_reserve": 200,
        "move_mul": 0.78, "kick": 30.0, "shake": 25,
        "sound": "gunshot_rifle",
    },
    P.WPN_TACTICAL_LMG: {
        # Superior Tier-S Tactical LMG: higher damage, faster RoF, tighter cone,
        # quicker reload, and integrated reflex optic.
        "name": "TACTICAL LMG", "damage": 20, "pellets": 1, "cooldown": 6,
        "mag": 100, "reload": 134, "range": 3200.0, "spread": 1.25,
        "reserve": 200, "max_reserve": 200,
        "move_mul": 0.83, "kick": 24.0, "shake": 21,
        "sound": "gunshot_rifle",
    },
}
# The weapon everyone spawns holding. The others have to be walked over.
DEFAULT_WEAPON = P.WPN_PISTOL
WEAPON_IDS = tuple(sorted(WEAPONS))


def weapon_stats(weapon_id):
    """Stats for a weapon id, falling back to the pistol.

    A peer can put any integer in the weapon field, so this must never
    raise and never hand back None for a caller that is about to index it.
    """
    return WEAPONS.get(weapon_id, WEAPONS[DEFAULT_WEAPON])


def kill_name(weapon_id):
    """What the kill confirm and death recap call the thing that did it."""
    if weapon_id == P.WPN_MELEE:
        return P.WPN_NAMES[P.WPN_MELEE].upper()
    return weapon_stats(weapon_id)["name"]

# ── Loadout ────────────────────────────────────────────────────────────
# A player OWNS a set of weapons, and may only switch to one they are
# carrying. Without this the number keys hand out the rifle and the SMG
# to anybody at any time, which makes every weapon pickup on the map
# pointless -- if the gun is free, nobody crosses the map for it, and the
# whole reason the OS-12 is slower and shorter-ranged evaporates.
#
# The spawn pistol is always owned. Pickups ADD to the set.


def owned_weapons(st):
    """Weapon ids this player is carrying, spawn pistol first."""
    carry = st.get("carry")
    if not carry:
        return [DEFAULT_WEAPON]
    return carry


def _weapon_reserve(st, weapon_id):
    """Reserve rounds for ``weapon_id`` (-1 = infinite, e.g. spawn pistol)."""
    stats = weapon_stats(weapon_id)
    if stats.get("reserve", -1) < 0:
        return -1
    return int(st.setdefault("reserve", {}).get(weapon_id, 0))


def _equip(st, weapon_id, tick=0):
    """Switch active weapon while preserving every gun's true mag & cooldown.

    Saves the outgoing gun's magazine and restores the incoming gun's saved
    magazine and fire-ready tick, eliminating the weapon-swap instant-reload
    and shotgun pump-cancel exploits.
    """
    weapon_id = int(weapon_id)
    old = st.get("weapon", DEFAULT_WEAPON)
    mags = st.setdefault("mags", {DEFAULT_WEAPON: weapon_stats(DEFAULT_WEAPON)["mag"]})
    if old in owned_weapons(st):
        mags[old] = int(st.get("ammo", mags.get(old, weapon_stats(old)["mag"])))
    st["weapon"] = weapon_id
    st["ammo"] = int(mags.get(weapon_id, weapon_stats(weapon_id)["mag"]))
    st["reload"] = 0
    st["melee"] = 0
    ready_at = int(st.setdefault("next_fire", {}).get(weapon_id, 0))
    st["cooldown"] = max(0, ready_at - int(tick))
    st["spread"] = min(st.get("spread", SPREAD_MIN), SPREAD_MAX * 0.4)
    st["dry_latch"] = False
    st["fire_latch"] = False


def _grant(st, weapon_id, equip=True, reserve_add=None, mag_fill=None, tick=0):
    """Add or top up a weapon in the player's loadout. -> (equipped, changed)"""
    weapon_id = int(weapon_id)
    stats = weapon_stats(weapon_id)
    carry = st.setdefault("carry", [DEFAULT_WEAPON])
    mags = st.setdefault("mags", {DEFAULT_WEAPON: weapon_stats(DEFAULT_WEAPON)["mag"]})
    reserves = st.setdefault("reserve", {DEFAULT_WEAPON: -1})
    is_new = weapon_id not in carry
    cap_res = int(stats.get("max_reserve", stats.get("reserve", -1)))
    base_res = int(stats.get("reserve", -1))
    if is_new:
        carry.append(weapon_id)
        mags[weapon_id] = int(stats["mag"] if mag_fill is None else mag_fill)
        reserves[weapon_id] = (-1 if base_res < 0 else
                               min(cap_res, int(base_res if reserve_add is None else reserve_add)))
        if equip:
            _equip(st, weapon_id, tick=tick)
        return (equip, True)
    # Already carried: top up reserve (and fill an empty mag) without hijacking hands.
    cur_mag = (int(st["ammo"]) if st.get("weapon") == weapon_id
               else int(mags.get(weapon_id, 0)))
    cur_res = int(reserves.get(weapon_id, 0))
    if base_res < 0:
        return (False, False)
    if cur_mag >= stats["mag"] and cur_res >= cap_res:
        return (False, False)
    add = int(stats["mag"] * 2 if reserve_add is None else reserve_add)
    if cur_mag == 0 and add > 0:
        put = min(stats["mag"], add)
        cur_mag = put
        add -= put
    new_res = min(cap_res, cur_res + add)
    mags[weapon_id] = cur_mag
    reserves[weapon_id] = new_res
    if st.get("weapon") == weapon_id:
        st["ammo"] = cur_mag
    return (False, True)

# ── Recoil / spread ─────────────────────────────────────────────────────
# A weapon that fires a perfect ray forever rewards holding the trigger and
# nothing else. Spread grows while the trigger is held and recovers while it
# is not, so sustained fire is a real decision.
#
# These two rates MUST be read together, and getting it wrong is silent.
# Growth happens ONCE PER SHOT -- the slowest gun in the game is the pistol,
# one shot every FIRE_COOLDOWN (12) ticks -- while recovery runs EVERY TICK.
# So the recovery that arrives between two pistol shots is
# SPREAD_RECOVER * 12, and if that is >= SPREAD_PER_SHOT the spread returns
# to exactly zero before the next shot and can never accumulate. The whole
# mechanic then does nothing at all, invisibly.
#
# The floor is therefore set by the SLOWEST weapon in the table, not the
# fastest: 0.55 / 12 ticks = 0.0458 per tick is the break-even rate.
SPREAD_PER_SHOT = 0.55
SPREAD_MAX = 11.0
# Deliberately under the pistol's break-even (0.0458), so every weapon can
# bank spread while firing and none of them can bank it while idle.
SPREAD_RECOVER = 0.04
# Below this the cone is invisible, so clamp it away entirely rather than
# making every bullet a random ray.
SPREAD_MIN = 0.0


def _collide(x, y, dx, dy, walls):
    """Axis-separated AABB slide, matching Player.move exactly."""
    box = pygame.Rect(int(x) - 16, int(y) - 16, 32, 32)
    box.x += int(dx)
    for w in walls:
        if box.colliderect(w):
            if dx > 0:
                box.right = w.left
            elif dx < 0:
                box.left = w.right
    box.y += int(dy)
    for w in walls:
        if box.colliderect(w):
            if dy > 0:
                box.bottom = w.top
            elif dy < 0:
                box.top = w.bottom
    return (box.centerx, box.centery)


def _collide_f(x, y, dx, dy, walls):
    """Float axis-separated AABB slide for smooth 360-deg 3D movement."""
    half = 16.0
    nx = float(x) + dx
    ny = float(y)
    for w in walls:
        if (nx + half > w.left and nx - half < w.right
                and ny + half > w.top and ny - half < w.bottom):
            if dx > 0.0:
                nx = float(w.left) - half
            elif dx < 0.0:
                nx = float(w.right) + half
    ny = ny + dy
    for w in walls:
        if (nx + half > w.left and nx - half < w.right
                and ny + half > w.top and ny - half < w.bottom):
            if dy > 0.0:
                ny = float(w.top) - half
            elif dy < 0.0:
                ny = float(w.bottom) + half
    return (nx, ny)


def step_move(x, y, mx, my, speed, walls, diagonal=0.707,
              angle=None, local_move=False):
    """Move one tick's worth, in px, and return the resolved (x, y).

    This is THE movement function, and both ends of the wire call it: the
    host while simulating, and the client while predicting. That is the
    entire reason a predicted position and an authoritative one can agree
    to the pixel -- a second copy of this maths would drift the moment one
    of them was tuned, and every prediction would visibly rubber-band.

    ``mx``/``my`` are the -1/0/1 axes the host already validated off the
    wire. ``speed`` is px per tick.
    """
    if local_move and angle is not None:
        fwd_in = -my
        side_in = mx
        if not fwd_in and not side_in:
            return (float(x), float(y))
        rad = math.radians(angle)
        ca, sa = math.cos(rad), math.sin(rad)
        dx = (ca * fwd_in - sa * side_in) * speed
        dy = (sa * fwd_in + ca * side_in) * speed
        if fwd_in and side_in:
            dx *= diagonal
            dy *= diagonal
        return _collide_f(x, y, dx, dy, walls)
    dx = mx * speed
    dy = my * speed
    if not dx and not dy:
        return (x, y)
    # Diagonal normalisation, matching m1's 0.707 factor: otherwise moving
    # diagonally is 41% faster than moving straight.
    if dx and dy:
        dx *= diagonal
        dy *= diagonal
    return _collide(x, y, dx, dy, walls)

# ── Host-side simulation ────────────────────────────────────────────────

# Rewind is deliberately short: enough to cover the 100 ms render delay and
# ordinary transit jitter, but not enough to let a client claim an old fight.
MAX_REWIND_TICKS = 24
# Gun-butt melee, any gun in hand (60 Hz ticks, sim px at 40 px/m). The swing
# lasts as long as game/melee3d.SWING_S so the pose and the hit line up.
MELEE_TICKS = 30
MELEE_HIT_TICK = 12
MELEE_COOLDOWN_TICKS = 42
MELEE_REACH = 76.0
MELEE_CONE = 0.55
MELEE_DAMAGE = 55
MELEE_BACK_DAMAGE = 200         # kills through full armour
MELEE_BACK_COS = 0.35
POSITION_HISTORY_TICKS = MAX_REWIND_TICKS + 4


class ArenaSim(object):
    """The authoritative match simulation. Host only, one instance.

    Deliberately headless: no drawing, no audio, no pygame surfaces beyond
    collision rects. That is what lets a whole match be run in a unit test
    in milliseconds, which is the only practical way to be confident about
    netcode.
    """

    def __init__(self, session, map_rows, score_limit=SCORE_LIMIT,
                 player_speed=5.0, map_name="yard", mode=MODE_FFA,
                 sprint_speed=8.2):
        self.session = session
        self.map_name = map_name
        # Minted by whoever starts hosting (see MatchScreen._start_hosting) and
        # published in match_state(). Empty on a client until the first state
        # packet arrives; the round-payout log keys on it so results from one
        # session can never be credited again in another.
        self.match_id = ""
        # Host-owned intermission expiry. True (standalone/headless sims):
        # _step_round restarts the next round itself, as always. False (the
        # MatchScreen host): the sim parks in intermission with
        # intermission_expired set and the screen resolves map votes /
        # rematch / lobby before rebuilding - never a blind restart.
        self.auto_restart = True
        self.intermission_expired = False
        # Opt-in Lobby Warmup Skirmish (host toggled): live sim with quick
        # non-scoring respawns; Defusal rounds/economy stay dormant.
        self.warmup = False
        self.utility = UtilitySystem()
        self.rules = Deathmatch(map_rows, score_limit, mode)
        self.walls = self.rules.walls
        self.cover = build_cover(map_rows)
        self.windows = build_windows(map_rows)
        self.prop_rects = build_prop_rects(map_name, map_rows)
        self.prop_boxes = prop_boxes_3d(map_name, map_rows)
        self.move_walls = self.walls + self.cover + self.windows + self.prop_rects
        self.speed = float(player_speed)
        # Sprint is a different top speed, not a multiplier on the weapon's,
        # so a rifle can still be slower than a sprinting pistol.
        self.sprint_speed = float(sprint_speed)
        self.tick = 0
        self.players = {}        # active id -> lightweight state dict
        self._position_history = deque(maxlen=POSITION_HISTORY_TICKS)
        self.lag_compensated_shots = 0
        self.rewind_ticks_total = 0
        self.suspended_players = {}  # id -> state held during reconnect grace
        self.finished = False
        # Set by _shoot; None until the first shot in the match. Reading it
        # before any shot has happened would be an AttributeError, which is
        # exactly what the tracer code did.
        self.last_shot = None
        self.shots = []
        self.shots_3d = []
        # Authoritative this-tick happenings for the client to play back.
        self.events = []
        self.dropped_pickups = []
        self._state_dirty = False
        # Pickups carry their own respawn timer so the host decides who gets
        # one; the client only ever draws what it is told exists.
        self.pickup_items = []
        self.defusal = (DF.DefusalRules(map_rows, win_rounds=score_limit)
                        if self.rules.mode == MODE_DEFUSAL else None)
        if self.defusal is None:
            for (px, py, kind, value) in pickups(map_rows):
                self.pickup_items.append({
                    "x": float(px), "y": float(py), "kind": kind,
                    "value": value, "ready_at": 0,
                })
        self.round_started = 0
        self._defusal_started = False

    # ── roster ──

    def add_player(self, player_id, nickname="", appearance_dict=None):
        """Seat a player. ``appearance_dict`` is their claimed cosmetic loadout.

        The parameter is not named ``appearance`` because that name is the
        module this method has to call into.
        """
        if player_id in self.players:
            return self.players[player_id]
        self.rules.register(player_id)
        if self.rules.mode in (MODE_TDM, MODE_DEFUSAL):
            self.rules.teams[player_id] = self.rules.balance_teams()
        if self.defusal is not None:
            self.defusal.register_player(player_id)
        pos = self.rules.respawn_at(player_id, self.tick)
        st = {
            "id": player_id,
            "nick": str(nickname)[:24],
            # Normalized here, at the seat, rather than trusting whatever
            # arrived on the wire: this is the point where a claimed item id
            # becomes a colour, and the catalog is the only thing allowed to
            # decide that. A peer wearing an item it never bought is a
            # cosmetic lie the victim sees, so it collapses to the default.
            "look": appearance.normalize(appearance_dict),
            "team": self.rules.team_of(player_id),
            "x": float(pos[0]),
            "y": float(pos[1]),
            "angle": 0.0,
            "pitch": 0.0,
            "hp": MAX_HP,
            "armour": 0,
            "dead": False,
            # Weapon state lives on the HOST, never the client. A client that
            # tracked its own ammo could simply decline to decrement it.
            "weapon": DEFAULT_WEAPON,
            "carry": [DEFAULT_WEAPON],
            "mags": {DEFAULT_WEAPON: weapon_stats(DEFAULT_WEAPON)["mag"]},
            "reserve": {DEFAULT_WEAPON: -1},
            "next_fire": {},
            "ammo": weapon_stats(DEFAULT_WEAPON)["mag"],
            "reload": 0,
            "cooldown": 0,
            # Latched while the trigger is held on an empty magazine, so one
            # dry pull is one dry click rather than one per tick. See the
            # firing block in _step_player.
            "dry_latch": False,
            "fire_latch": False,
            "spread": SPREAD_MIN,
            "muzzle": 0,          # ticks left of muzzle flash, for the view
            "melee": 0,           # ticks left of the gun-butt swing
            "melee_cd": 0,        # ticks until the next one may start
            "sprinting": False,
            "ads": False,
            # Whether the player actually moved this tick. Drives PS_MOVING so
            # a remote client can play the walk cycle: the sprite's bob keys
            # off the state, and reporting "moving" only while sprinting meant
            # ordinary walking arrived looking like standing still.
            "moving": False,
            # The last input sequence the host acted on. Echoed to the owner
            # so their client can drop exactly what was consumed.
            "ack": P.ACK_NONE,
        }
        self.players[player_id] = st
        return st

    def suspend_player(self, player_id):
        """Hide a briefly disconnected player while retaining their full state."""
        st = self.players.pop(player_id, None)
        if st is None:
            return None
        self.suspended_players[player_id] = st
        self.rules.suspended.add(player_id)
        return st

    def resume_player(self, player_id):
        """Restore a reserved player to the live world without resetting score."""
        st = self.suspended_players.pop(player_id, None)
        if st is None:
            return None
        self.rules.suspended.discard(player_id)
        self.rules.register(player_id)
        self.players[player_id] = st
        return st

    def expire_suspended_player(self, player_id):
        """Finally remove a disconnected seat after its reconnect grace ends."""
        if player_id not in self.suspended_players:
            return False
        self.suspended_players.pop(player_id, None)
        self.remove_player(player_id)
        return True

    def remove_player(self, player_id):
        self.players.pop(player_id, None)
        self.suspended_players.pop(player_id, None)
        if self.defusal is not None:
            self.defusal.remove_player(player_id)
        self.rules.suspended.discard(player_id)
        self.rules.teams.pop(player_id, None)
        # A returning player is a new decision, not a carried-over one: they get
        # auto-seated again rather than landing on a side they never asked for
        # in this session.
        self.rules.release_team(player_id)
        self.rules.kills.pop(player_id, None)
        self.rules.deaths.pop(player_id, None)
        self.rules.assists.pop(player_id, None)
        self.rules.streaks.pop(player_id, None)
        self.rules.respawn.pop(player_id, None)

    def pick_team(self, player_id, team):
        """Seat a player on a side by choice, keeping the entity in step.

        The team lives in two places -- the rules table and the per-player
        record that becomes the snapshot -- and friendly-fire suppression reads
        the latter. Setting only one would let a player pick KRAP and still be
        shot by their own team.
        """
        try:
            player_id = int(player_id)
        except (TypeError, ValueError):
            return False
        if not self.rules.claim_team(player_id, team):
            return False
        st = self.players.get(player_id)
        if st is not None:
            st["team"] = self.rules.team_of(player_id)
        return True

    def rebalance_teams(self):
        """Host action: even up the seats nobody chose."""
        self.rules.rebalance()
        for player_id, st in self.players.items():
            st["team"] = self.rules.team_of(player_id)

    def buy_item(self, player_id, item_id):
        """Authoritative Defusal Buy Menu purchase. -> (ok, note)."""
        if self.defusal is None:
            return False, "BUY MENU IS FOR BOMB DEFUSAL ONLY"
        return self.defusal.buy_item(self, player_id, item_id)

    def start_defusal_match(self):
        """Place teams on Attack/Defense spawns, assign SZ-84 bomb, start Round 1."""
        if self.defusal is not None:
            self._defusal_started = True
            self.defusal.start_round(self, self.tick, reset_economy=True)

    # ── simulation ──

    def step(self):
        """Advance one fixed sim tick and publish the resulting snapshot.

        Order matters: read intent, move, resolve deaths, then publish.
        Snapshotting before the move would send the world one tick stale
        every time, which reads to the client as input lag.
        """
        self.tick += 1
        t = self.tick
        # Clear per-tick view feedback. last_shot is only ever written by
        # _shoot, so without this a single shot would be re-read by every
        # later tick and the camera would kick forever.
        self.last_shot = None
        self.shots = []
        self.shots_3d = []
        self.events = []
        self._state_dirty = False
        if self.dropped_pickups:
            self.dropped_pickups = [d for d in self.dropped_pickups
                                    if d["expires_at"] > t]
        is_warmup = bool(getattr(self, "warmup", False))
        if self.defusal is not None and not self._defusal_started and not is_warmup:
            self.start_defusal_match()

        util = getattr(self, "utility", None)
        for pid, st in list(self.players.items()):
            # Respawn before moving, so a returning player can act on the
            # very tick they appear rather than standing still for one.
            if st["dead"]:
                if is_warmup:
                    if t >= self.rules.respawn.get(pid, 0):
                        self._reset_loadout(st, t)
                elif self.defusal is None and self.rules.alive(pid, t):
                    self._reset_loadout(st, t)
            if st["dead"]:
                continue
            # First-tick spawn grant for arena/warmup joins (host, joiners,
            # bots): add_player never resets loadout, so grant here once.
            if (util is not None and (self.defusal is None or is_warmup)
                    and pid not in util._arena_cycle):
                util.grant_arena_spawn(pid)
            inp = self.session.consume_input(pid)
            self._step_player(st, inp)
            self._step_pickups(st)

        if util is not None:
            util.step(self)

        if is_warmup:
            pass
        elif self.defusal is not None:
            self.defusal.step(self)
        else:
            self._step_round(t)
        self._remember_positions(t)
        self.session.tick = t
        self.session.world = self.snapshot_entities()
        if self.session.is_host:
            # Events ride along with every snapshot rather than on their own
            # schedule: they are small, and tying them to the snapshot means
            # one packet per 3 ticks instead of two.
            if self.events:
                self.session.send_events(self.tick, self.events)
            if (t % 3 == 0):
                self.session.broadcast()
            else:
                b_udp = getattr(self.session, "broadcast_udp", None)
                if b_udp is not None:
                    b_udp()
            # Match rules (scores, clock, teams, pickup timers) change far
            # more slowly than positions, so they ride at 2 Hz. Sending them
            # with every snapshot would triple the per-player list for data
            # that is identical twenty times in a row.
            if self._state_dirty or t % max(1, P.TICK_RATE // P.MATCH_STATE_HZ) == 0:
                # Defensive: a hand-rolled session (the headless tools and the
                # smoke-test fakes) implements only the methods it needs.
                # Rules reporting is presentation, so a transport that cannot
                # carry it must not take the whole match down with it.
                send_state = getattr(self.session, "send_match_state", None)
                if send_state is not None:
                    send_state(self.match_state())

    def _reset_loadout(self, st, t):
        """Full respawn: position, health, and the spawn pistol.

        Death strips every picked-up gun back to the spawn pistol, so a kill
        actually costs the victim their loadout and map control keeps
        mattering all match.
        """
        self._place(st, t)
        st["hp"] = MAX_HP
        st["armour"] = 0
        st["carry"] = [DEFAULT_WEAPON]
        st["mags"] = {DEFAULT_WEAPON: weapon_stats(DEFAULT_WEAPON)["mag"]}
        st["reserve"] = {DEFAULT_WEAPON: -1}
        st["next_fire"] = {}
        st["weapon"] = DEFAULT_WEAPON
        st["ammo"] = weapon_stats(DEFAULT_WEAPON)["mag"]
        st["reload"] = 0
        st["cooldown"] = 0
        st["spread"] = SPREAD_MIN
        st["muzzle"] = 0
        st["melee"] = 0
        st["dry_latch"] = False
        st["fire_latch"] = False
        util = getattr(self, "utility", None)
        if util is not None and (self.defusal is None or getattr(self, "warmup", False)):
            util.grant_arena_spawn(st["id"])

    def _place(self, st, t):
        """Move a player to a safe spawn point."""
        pos = self.rules.respawn_at(st["id"], t)
        st["x"], st["y"] = float(pos[0]), float(pos[1])
        st["dead"] = False

    def _step_round(self, t):
        """Close the round on a score limit, overtime decider, or clock."""
        rules = self.rules
        if rules.phase == "live":
            if rules.winner is not None:
                self.finished = True
                rules.start_intermission(t)
            elif t - self.round_started >= ROUND_TICKS:
                if rules.mode == MODE_TDM:
                    a = rules.team_score(TEAM_IPA)
                    b = rules.team_score(TEAM_KRAP)
                    if a == b and a > 0:
                        rules.start_overtime(t)
                        return
                else:
                    board = rules.scoreboard()
                    if len(board) >= 2 and board[0][1] > 0 and board[0][1] == board[1][1]:
                        rules.start_overtime(t)
                        return
                    if board and board[0][1] > 0:
                        rules.winner = board[0][0]
                self.finished = True
                rules.start_intermission(t)
        elif rules.phase == "overtime":
            if rules.winner is not None or t >= rules.phase_until:
                self.finished = True
                rules.start_intermission(t)
        elif rules.phase == "intermission" and t >= rules.phase_until:
            if getattr(self, "auto_restart", True):
                self.begin_next_round(t)
            else:
                # Parked: the host resolves votes/rematch at expiry. Staying
                # in intermission (finished) keeps the dossier up and the
                # round from silently restarting under it.
                self.intermission_expired = True

    def begin_next_round(self, t):
        """Reset for the next round on this same sim (auto-restart path)."""
        self.rules.reset_round(t)
        self.finished = False
        self.intermission_expired = False
        self.round_started = t
        self.dropped_pickups = []
        util = getattr(self, "utility", None)
        if util is not None:
            util.reset()
        for pk in self.pickup_items:
            pk["ready_at"] = 0
        for st in self.players.values():
            self._reset_loadout(st, t)

    def _step_player(self, st, inp):
        """Advance one player one tick: weapons, movement, firing."""
        pid = st["id"]
        # The ack travels back so the owner's client knows exactly which of
        # its inputs the host has folded in. Everything after this point is
        # decided by the host, never the client.
        if inp:
            seq = inp.get("q")
            if seq is not None:
                st["ack"] = int(seq) & 0xFFFFFFFF

        # Spread recovers whether or not the trigger is held, so tapping is
        # accurate and holding is not.
        st["spread"] = max(SPREAD_MIN, st["spread"] - SPREAD_RECOVER)
        if st["muzzle"] > 0:
            st["muzzle"] -= 1
        if st.get("melee_cd", 0) > 0:
            st["melee_cd"] -= 1

        stats = weapon_stats(st["weapon"])

        # ── weapon switch ──
        # Applied BEFORE the firing decision, so pressing 2 equips the OS-12
        # and that same tick fires it. Doing it after made the first press
        # fire the old gun and only equip the new one, which reads as the key
        # being ignored.
        #
        # Ownership is enforced here, on the host: a client that requests a
        # gun it has not picked up is refused, so pickups keep mattering.
        if inp:
            want = inp.get("w")
            if want is not None and want != st["weapon"] \
                    and want in owned_weapons(st):
                _equip(st, want, tick=self.tick)
                stats = weapon_stats(st["weapon"])
            elif inp.get("wcycle"):
                carry = owned_weapons(st)
                if len(carry) > 1:
                    try:
                        nxt = carry[(carry.index(st["weapon"]) + 1) % len(carry)]
                    except ValueError:
                        nxt = carry[0]
                    _equip(st, nxt, tick=self.tick)
                    stats = weapon_stats(st["weapon"])

        # ── reload ──
        # Reload pulls from the weapon's reserve pool (-1 = infinite pistol).
        res = _weapon_reserve(st, st["weapon"])
        if st["reload"] > 0:
            st["reload"] -= 1
            if st["reload"] == 0:
                need = max(0, stats["mag"] - st["ammo"])
                if res < 0:
                    st["ammo"] = stats["mag"]
                else:
                    take = min(need, res)
                    st["ammo"] += take
                    st["reserve"][st["weapon"]] = res - take
                st.setdefault("mags", {})[st["weapon"]] = st["ammo"]
        elif inp and st.get("melee", 0) <= 0 \
                and ((inp.get("b", 0) or 0) & P.F_RELOAD) \
                and st["ammo"] < stats["mag"] and (res < 0 or res > 0):
            st["reload"] = stats["reload"]

        if st["reload"] <= 0 and st["cooldown"] > 0:
            st["cooldown"] -= 1

        # ── movement ──
        buttons = (inp.get("b", 0) or 0) if inp else 0
        mx = inp.get("mx", 0) if inp else 0
        my = inp.get("my", 0) if inp else 0
        # Defusal freeze-time lock & hold-[E] plant/defuse lock. Warmup
        # skirmish skips both: defusal.step() is dormant there, so the round
        # would otherwise sit in "freeze" forever and lock movement for good.
        locked_move = False
        if self.defusal is not None and not getattr(self, "warmup", False):
            if self.defusal.freeze_active():
                locked_move = True
            if self.defusal.handle_interact(self, pid, bool(buttons & P.F_INTERACT)):
                locked_move = True
        if locked_move:
            mx, my = 0, 0
        # Explicit drop ([G]) and floor weapon swap/pickup (tap [E]) when not
        # locked inside a bomb plant/defuse action.
        if inp and not (self.defusal is not None and self.defusal.action_pid == pid):
            if inp.get("wdrop"):
                self._drop_active_weapon(st)
                stats = weapon_stats(st["weapon"])
            elif inp.get("wpickup"):
                self._pickup_swap_drop(st)
                stats = weapon_stats(st["weapon"])
            elif inp.get("wthrow") and not locked_move:
                util = getattr(self, "utility", None)
                if util is not None:
                    util.throw(self, pid, want_kind=int(inp["wthrow"]))

        local_move = bool(buttons & P.F_LOCAL_MOVE)
        # Any input on either movement axis counts as walking, sprint included.
        # This is what the client's walk cycle reads; see the "moving" field.
        st["moving"] = bool(mx or my)
        # Sprinting is faster but slower to aim and blocks firing, so it is
        # a real commitment rather than a free movement upgrade.
        wants_ads = bool(buttons & P.F_ADS)
        can_sprint = (my < 0) if local_move else bool(mx or my)
        st["sprinting"] = bool(buttons & P.F_SPRINTING) and can_sprint \
            and not wants_ads and st["reload"] <= 0
        st["ads"] = wants_ads and not st["sprinting"] \
            and st["reload"] <= 0
        speed = (self.sprint_speed if st["sprinting"]
                 else self.speed * stats["move_mul"]
                 * (ADS_MOVE_MUL if st["ads"] else 1.0))
        if local_move:
            speed *= MOVE_3D_MUL
        angle = inp.get("a") if inp else None
        if angle is not None:
            st["angle"] = angle % 360.0
        if inp and "p" in inp:
            st["pitch"] = float(inp["p"])
        elif not local_move:
            st["pitch"] = 0.0
        st["x"], st["y"] = step_move(st["x"], st["y"], mx, my, speed,
                                     self.move_walls, angle=st["angle"],
                                     local_move=local_move)
        self.rules.note_position(pid, (st["x"], st["y"]))

        # ── firing ──
        if locked_move:
            st["melee"] = 0
            return
        swinging = self._step_melee(st, inp)
        if not (buttons & P.F_FIRING):
            # Releasing the trigger rearms both dry clicks and semi-auto fire.
            st["dry_latch"] = False
            st["fire_latch"] = False
            return
        if swinging:
            return
        if st["sprinting"]:
            return
        if st["ammo"] <= 0:
            if st.get("dry_latch"):
                return
            st["dry_latch"] = True
            self.events.append([P.EV_EMPTY, st["id"], 0, 0,
                                st["x"], st["y"]])
            if st["reload"] <= 0 and (res < 0 or res > 0):
                st["reload"] = weapon_stats(st["weapon"])["reload"]
            return
        if st["reload"] > 0:
            return
        if stats.get("semi") and st.get("fire_latch"):
            return
        if st["cooldown"] > 0:
            return
        # Opening fire immediately ends spawn invulnerability.
        self.rules.cancel_protection(pid)
        rewind_tick = self._bounded_rewind_tick(inp.get("rt") if inp else None)
        pitch_in = inp.get("p") if (inp and "p" in inp) else None
        self._shoot(st, weapon_stats(st["weapon"]), rewind_tick=rewind_tick,
                    pitch_3d=pitch_in)

    def _step_melee(self, st, inp):
        """Start or advance the gun-butt swing. True while the gun is busy."""
        if inp and inp.get("wmelee") and st.get("melee_cd", 0) <= 0:
            st["melee"] = MELEE_TICKS
            st["melee_cd"] = MELEE_COOLDOWN_TICKS
            st["reload"] = 0
            self.rules.cancel_protection(st["id"])
            return True
        if st.get("melee", 0) <= 0:
            return False
        st["melee"] -= 1
        if st["melee"] == MELEE_TICKS - MELEE_HIT_TICK:
            self._melee_hit(st, self._bounded_rewind_tick(inp.get("rt") if inp else None))
        return True

    def _melee_hit(self, st, rewind_tick):
        """Land the swing on the nearest enemy in front, as the attacker saw it."""
        frame = self._history_frame(rewind_tick) if rewind_tick is not None else None
        team = st.get("team", TEAM_NONE)
        friendly = self.rules.mode in (MODE_TDM, MODE_DEFUSAL) and team != TEAM_NONE
        rad = math.radians(st["angle"])
        fx, fy = math.cos(rad), math.sin(rad)
        best, best_d = None, MELEE_REACH
        for other in self.players.values():
            oid = other["id"]
            if oid == st["id"] or other["dead"] or (friendly and other.get("team") == team):
                continue
            x, y = other["x"], other["y"]
            if frame is not None and oid in frame:
                x, y, was_dead, _team, life = frame[oid]
                if was_dead or life != self.rules.spawned_at.get(oid, 0):
                    continue
            dx, dy = x - st["x"], y - st["y"]
            d = math.hypot(dx, dy)
            if d > best_d or (d > 12.0 and (dx * fx + dy * fy) / d < MELEE_CONE):
                continue
            # The same trace a bullet uses, eye to chest: walls, tall props and
            # window frames stop the stock, waist-high cover does not.
            bearing = math.degrees(math.atan2(dy, dx)) if d > 1.0 else st["angle"]
            pitch = -math.degrees(math.atan2(0.30, max(0.4, d * K_3D)))
            kind, _tid, _dist_px, _zone, end3 = hitscan3d(
                st["x"], st["y"], bearing % 360.0, pitch, self.walls, self.cover,
                [(oid, x, y)], range_px=MELEE_REACH + 8.0,
                windows=self.windows, props=self.prop_boxes)
            if kind == "player":
                best, best_d = (other, end3), d
        if best is None:
            return
        victim, end3 = best
        vid = victim["id"]
        if self.rules.protection_flag(vid, self.tick):
            return
        va = math.radians(victim["angle"])
        back = math.cos(va) * fx + math.sin(va) * fy > MELEE_BACK_COS
        dmg = MELEE_BACK_DAMAGE if back else MELEE_DAMAGE
        ix, iy = end3[0] / K_3D, -end3[2] / K_3D
        self.damage(vid, dmg, killer_id=st["id"], weapon=P.WPN_MELEE)
        if not victim["dead"]:
            self.events.append([P.EV_HIT, st["id"], vid, dmg, ix, iy])
        self.events.append([P.EV_WOUND, st["id"], vid,
                            P.pack_wound(end3[1], "chest", P.WPN_MELEE), ix, iy])

    def _remember_positions(self, tick):
        """Keep a small authoritative record for fair, bounded hit checks."""
        frame = {}
        for pid, st in self.players.items():
            frame[pid] = (float(st["x"]), float(st["y"]), bool(st["dead"]),
                          st.get("team", TEAM_NONE),
                          self.rules.spawned_at.get(pid, 0))
        history = getattr(self, "_position_history", None)
        if history is None:
            self._position_history = deque(maxlen=POSITION_HISTORY_TICKS)
            history = self._position_history
        history.append((int(tick) & 0xFFFFFFFF, frame))

    def _bounded_rewind_tick(self, requested):
        """Validate client display time and cap it to a short recent window."""
        if (not isinstance(requested, int) or isinstance(requested, bool)
                or not 0 <= requested <= 0xFFFFFFFF):
            return None
        now = int(self.tick) & 0xFFFFFFFF
        age = (now - requested) & 0xFFFFFFFF
        # A future timestamp (including ambiguous wraparound) is treated as
        # current time, never as permission to reach further into history.
        if age >= 0x80000000:
            return now
        return (now - min(age, MAX_REWIND_TICKS)) & 0xFFFFFFFF

    def _history_frame(self, tick):
        """Return the closest recorded frame at or before ``tick``."""
        history = getattr(self, "_position_history", ())
        if not history:
            return None
        wanted = int(tick) & 0xFFFFFFFF
        selected = None
        best_age = 0x80000000
        for frame_tick, frame in history:
            age = (wanted - frame_tick) & 0xFFFFFFFF
            if age < best_age:
                selected, best_age = frame, age
        return selected

    def _step_pickups(self, st):
        """Take any map pickup or corpse weapon drop the player walks over."""
        if st["dead"]:
            return
        # Check temporary corpse drops first (walk-over loot).
        for drop in list(self.dropped_pickups):
            if (drop.get("ignore_pid") == st["id"]
                    and self.tick < drop.get("ignore_until", 0)):
                continue
            if _dist((st["x"], st["y"]), (drop["x"], drop["y"])) > PICKUP_RADIUS:
                continue
            wpn = drop["value"]
            if self.defusal is not None:
                # In Defusal, only auto-loot a primary drop if player has no primary yet
                has_pri = any(w in DF.PRIMARY_WEAPONS for w in owned_weapons(st))
                if wpn in DF.PRIMARY_WEAPONS and has_pri:
                    continue
                if wpn in DF.SECONDARY_WEAPONS:
                    if wpn in owned_weapons(st):
                        continue
                    if wpn == P.WPN_SUPP_PISTOL and P.WPN_PISTOL in owned_weapons(st):
                        # Upgrade free spawn pistol cleanly without holding two sidearms
                        st["carry"].remove(P.WPN_PISTOL)
                        st.get("mags", {}).pop(P.WPN_PISTOL, None)
                        st.get("reserve", {}).pop(P.WPN_PISTOL, None)
            auto_eq = (st["weapon"] == DEFAULT_WEAPON and st["reload"] <= 0
                       and st["muzzle"] <= 0)
            equipped, changed = _grant(
                st, wpn, equip=auto_eq,
                reserve_add=drop["reserve"], mag_fill=drop["mag"],
                tick=self.tick)
            if not changed:
                continue
            if self.defusal is not None:
                st["carry"] = sorted(
                    st["carry"],
                    key=lambda w: (0 if w in DF.PRIMARY_WEAPONS else 1, w),
                )
            self.dropped_pickups.remove(drop)
            self._state_dirty = True
            code = PK_LOOT_DROP if equipped else (PK_STOWED if drop["mag"] else PK_REFILL)
            self.events.append([P.EV_PICKUP, st["id"], wpn, code,
                                drop["x"], drop["y"]])
            break

        for pk in self.pickup_items:
            if pk["ready_at"] > self.tick:
                continue
            if _dist((st["x"], st["y"]), (pk["x"], pk["y"])) > PICKUP_RADIUS:
                continue
            kind, value = pk["kind"], pk["value"]
            if kind == "health":
                if st["hp"] >= MAX_HP:
                    continue
                st["hp"] = min(MAX_HP, st["hp"] + value)
                code = PK_HEALTH
            elif kind == "armour":
                if st["armour"] >= MAX_ARMOUR:
                    continue
                st["armour"] = min(MAX_ARMOUR, st["armour"] + value)
                code = PK_ARMOUR
            else:
                already = value in owned_weapons(st)
                auto_eq = (not already and st["weapon"] == DEFAULT_WEAPON
                           and st["reload"] <= 0 and st["muzzle"] <= 0)
                equipped, changed = _grant(st, value, equip=auto_eq, tick=self.tick)
                if not changed:
                    continue
                code = (PK_REFILL if already else
                        (PK_EQUIPPED if equipped else PK_STOWED))
            pk["ready_at"] = self.tick + PICKUP_RESPAWN_TICKS
            self._state_dirty = True
            self.events.append([P.EV_PICKUP, st["id"], value, code,
                                pk["x"], pk["y"]])

    def _spawn_weapon_drop(self, wpn, x, y, mag, reserve, *, ignore_pid=None):
        """Place one weapon drop onto the floor, respecting mode lifetime & caps."""
        life = ((DF.ROUND_TICKS + 600) if self.defusal is not None
                else DROP_LIFETIME_TICKS)
        cap = (DEFUSAL_MAX_DROPPED_PICKUPS if self.defusal is not None
               else MAX_DROPPED_PICKUPS)
        self.dropped_pickups.append({
            "x": float(x), "y": float(y),
            "kind": "drop", "value": int(wpn),
            "mag": int(mag), "reserve": max(0, int(reserve)),
            "expires_at": self.tick + life,
            "ignore_pid": ignore_pid,
            "ignore_until": (self.tick + DROP_REGRAB_TICKS) if ignore_pid is not None else 0,
        })
        if len(self.dropped_pickups) > cap:
            del self.dropped_pickups[:-cap]
        self._state_dirty = True

    def _drop_active_weapon(self, st):
        """Explicit ``[G]`` drop: toss held weapon forward (or SZ-84 bomb if holding default pistol)."""
        pid = st["id"]
        wpn = st.get("weapon", DEFAULT_WEAPON)
        rad = math.radians(st.get("angle", 0.0))
        dx, dy = _collide_f(st["x"], st["y"], math.cos(rad) * 26.0,
                            math.sin(rad) * 26.0, self.move_walls)
        if wpn == DEFAULT_WEAPON:
            if self.defusal is not None:
                if self.defusal.drop_bomb(self, pid, dx, dy):
                    self._state_dirty = True
            return
        carry = list(owned_weapons(st))
        if wpn not in carry:
            return
        mags = st.setdefault("mags", {})
        reserves = st.setdefault("reserve", {})
        cur_mag = int(st.get("ammo", mags.get(wpn, 0)))
        cur_res = max(0, _weapon_reserve(st, wpn))
        carry.remove(wpn)
        mags.pop(wpn, None)
        reserves.pop(wpn, None)
        if not carry:
            carry = [DEFAULT_WEAPON]
            mags[DEFAULT_WEAPON] = weapon_stats(DEFAULT_WEAPON)["mag"]
            reserves[DEFAULT_WEAPON] = -1
        if self.defusal is not None:
            carry = sorted(
                carry,
                key=lambda w: (0 if w in DF.PRIMARY_WEAPONS else 1, w),
            )
        st["carry"] = carry
        _equip(st, carry[0], tick=self.tick)
        self._spawn_weapon_drop(wpn, dx, dy, cur_mag, cur_res, ignore_pid=pid)
        self.events.append([P.EV_PICKUP, pid, wpn, PK_DROPPED, dx, dy])

    def _pickup_swap_drop(self, st):
        """Explicit tap ``[E]`` pickup/swap for the nearest floor weapon within reach."""
        if not self.dropped_pickups:
            return
        best = None
        best_d = WEAPON_SWAP_RADIUS + 0.01
        pos = (st["x"], st["y"])
        for drop in self.dropped_pickups:
            d = _dist(pos, (drop["x"], drop["y"]))
            if d <= best_d:
                best_d = d
                best = drop
        if best is None:
            return
        wpn = int(best["value"])
        pid = st["id"]
        carry = list(owned_weapons(st))
        mags = st.setdefault("mags", {})
        reserves = st.setdefault("reserve", {})
        if self.defusal is not None:
            if wpn in carry:
                _eq, changed = _grant(
                    st, wpn, equip=False,
                    reserve_add=best["mag"] + best["reserve"], tick=self.tick)
                if not changed:
                    return
                self.dropped_pickups.remove(best)
                self._state_dirty = True
                self.events.append([P.EV_PICKUP, pid, wpn, PK_REFILL, best["x"], best["y"]])
                return
            slot_set = (DF.PRIMARY_WEAPONS if wpn in DF.PRIMARY_WEAPONS
                        else DF.SECONDARY_WEAPONS)
            replaced = [w for w in carry if w in slot_set and w != wpn]
            for old_w in replaced:
                cur_mag = int(st["ammo"] if st.get("weapon") == old_w else mags.get(old_w, 0))
                cur_res = max(0, _weapon_reserve(st, old_w))
                carry.remove(old_w)
                mags.pop(old_w, None)
                reserves.pop(old_w, None)
                if old_w != DEFAULT_WEAPON:
                    self._spawn_weapon_drop(
                        old_w, best["x"], best["y"], cur_mag, cur_res, ignore_pid=pid)
            st["carry"] = carry
            _grant(st, wpn, equip=True, reserve_add=best["reserve"],
                   mag_fill=best["mag"], tick=self.tick)
            st["carry"] = sorted(
                st["carry"],
                key=lambda w: (0 if w in DF.PRIMARY_WEAPONS else 1, w),
            )
        else:
            _eq, changed = _grant(
                st, wpn, equip=True, reserve_add=best["reserve"],
                mag_fill=best["mag"], tick=self.tick)
            if not changed:
                return
        self.dropped_pickups.remove(best)
        self._state_dirty = True
        self.events.append([P.EV_PICKUP, pid, wpn, PK_SWAPPED, best["x"], best["y"]])

    def _drop_weapon_on_death(self, st):
        """Drop the victim's picked-up weapon onto the floor."""
        carry = [w for w in owned_weapons(st) if w != DEFAULT_WEAPON]
        if not carry:
            return
        if self.defusal is not None:
            pris = [w for w in carry if w in DF.PRIMARY_WEAPONS]
            wpn = pris[0] if pris else carry[0]
        else:
            wpn = st["weapon"] if st["weapon"] in carry else carry[-1]
        stats = weapon_stats(wpn)
        mags = st.get("mags") or {}
        cur_mag = int(st["ammo"] if st["weapon"] == wpn else mags.get(wpn, 0))
        cur_res = max(0, _weapon_reserve(st, wpn))
        total = cur_mag + cur_res
        if total <= 0:
            total = stats["mag"]
        drop_mag = min(stats["mag"], max(1, total))
        drop_res = max(0, total - drop_mag)
        self._spawn_weapon_drop(wpn, st["x"], st["y"], drop_mag, drop_res)

    def _shoot(self, st, stats, rewind_tick=None, pitch_3d=None):
        """Trace this weapon's pellets and apply any damage.

        Every pellet is resolved independently against the same wall list, so
        a multi-pellet weapon can hit two different players with one pull.
        No arena gun throws more than one pellet today, but the mechanism
        stays so a shotgun can be added without touching hit resolution.
        """
        st["ammo"] -= 1
        st.setdefault("mags", {})[st["weapon"]] = st["ammo"]
        st["cooldown"] = stats["cooldown"]
        st.setdefault("next_fire", {})[st["weapon"]] = self.tick + stats["cooldown"]
        st["muzzle"] = 4
        # A round is in the chamber now, so the next dry pull may click.
        st["dry_latch"] = False
        if stats.get("semi"):
            st["fire_latch"] = True
        # Spread grows per SHOT, not per pellet, or a multi-pellet weapon
        # would be uncontrollable on its first pull and useless ever after.
        st["spread"] = min(SPREAD_MAX, st["spread"] + SPREAD_PER_SHOT)
        if st["ammo"] <= 0:
            res = _weapon_reserve(st, st["weapon"])
            if res < 0 or res > 0:
                st["reload"] = stats["reload"]

        targets = []
        history_frame = (self._history_frame(rewind_tick)
                         if rewind_tick is not None else None)
        target_lives = {}
        for other in self.players.values():
            oid = other["id"]
            if oid == st["id"] or other["dead"]:
                continue
            x, y = other["x"], other["y"]
            if history_frame is not None and oid in history_frame:
                hx, hy, was_dead, _old_team, life = history_frame[oid]
                if was_dead or life != self.rules.spawned_at.get(oid, 0):
                    continue
                x, y = hx, hy
                target_lives[oid] = life
            targets.append((oid, x, y))
        if rewind_tick is not None:
            self.lag_compensated_shots = getattr(self, "lag_compensated_shots", 0) + 1
            self.rewind_ticks_total = getattr(self, "rewind_ticks_total", 0) + min(
                (self.tick - rewind_tick) & 0xFFFFFFFF, MAX_REWIND_TICKS)

        # Team rules: a teammate is not a target. Firing through them is
        # still possible (the ray stops at the nearest body), but no damage
        # is applied -- otherwise team play is a shooting gallery at your own
        # side and every corridor is a dilemma.
        my_team = st.get("team", TEAM_NONE)
        friendly = self.rules.mode in (MODE_TDM, MODE_DEFUSAL) and my_team != TEAM_NONE

        # Farthest pellet impact, so a multi-pellet tracer reads as one blast.
        best_dist = 0.0
        hit_points = {}
        head_hits = set()
        cone = stats["spread"] + st["spread"]
        if st.get("ads"):
            cone *= 0.48
        pellets = max(1, int(stats["pellets"]))
        use_3d = pitch_3d is not None
        base_pitch = float(pitch_3d) if use_3d else 0.0
        end3_best = None
        pellet_ends3 = []
        wound_hits = []
        for i in range(pellets):
            angle = st["angle"]
            pitch = base_pitch
            if cone > 0.0:
                # Deterministic fan rather than a random ray: the spread is a
                # cone the host owns, so keeping it reproducible means tests
                # can assert an exact hit pattern. Pellets alternate either
                # side, so the pattern stays centred on the crosshair instead
                # of drifting in one direction across the magazine.
                if use_3d and pellets > 1:
                    if i > 0:
                        # Two-ring pattern (3 tight core + outer skirt) so
                        # close-range blasts stay lethal instead of leaving a
                        # donut hole around the crosshair.
                        if pellets >= 6 and i <= 3:
                            ring_a = (i - 1) * (math.tau / 3.0) + 0.35
                            ring_r = cone * 0.24
                        else:
                            outer_n = max(1, pellets - (4 if pellets >= 6 else 1))
                            idx = i - (4 if pellets >= 6 else 1)
                            ring_a = idx * (math.tau / float(outer_n))
                            ring_r = cone * 0.50
                        angle += math.cos(ring_a) * ring_r
                        pitch = max(-65.0, min(65.0,
                                    pitch + math.sin(ring_a) * ring_r))
                else:
                    t = (i / float(pellets - 1)) * 2.0 - 1.0 if pellets > 1 else 0.0
                    angle += t * cone * 0.5
            rad = math.radians(angle)
            zone = "chest"
            if use_3d:
                kind, tid, dist, zone, end3 = hitscan3d(
                    st["x"], st["y"], angle % 360.0, pitch,
                    self.walls, self.cover, targets,
                    range_px=stats["range"],
                    windows=self.windows, props=self.prop_boxes)
                pellet_ends3.append(end3)
            else:
                kind, tid, dist = hitscan(st["x"], st["y"], angle % 360.0,
                                          self.walls + self.prop_rects, targets,
                                          range_px=stats["range"])
                end3 = None
            if dist > best_dist:
                best_dist = dist
                end3_best = end3
            if kind != "player":
                continue
            victim = self.players.get(tid)
            if victim is None or victim["dead"]:
                continue
            if (tid in target_lives and target_lives[tid]
                    != self.rules.spawned_at.get(tid, 0)):
                continue
            if friendly and victim.get("team") == my_team:
                # Friendly fire blocks the ray (nearest body wins) but deals
                # no damage.
                continue
            hs_mul = HEADSHOT_MUL
            if (zone == "head" and self.defusal is not None
                    and self.defusal.helmet.get(tid, False)):
                # Vest + Helmet softens non-sniper headshots; bolt sniper stays 1-tap
                hs_mul = 1.18 if st.get("weapon") != P.WPN_SNIPER else 1.95
            elif zone == "head" and st.get("weapon") == P.WPN_SNIPER:
                hs_mul = 1.95
            mul = (hs_mul if zone == "head" else
                   LEGSHOT_MUL if zone == "legs" else 1.0)
            pdmg = max(1, int(round(stats["damage"] * mul)))
            if zone == "head":
                head_hits.add(tid)
            ix = st["x"] + math.cos(rad) * dist
            iy = st["y"] + math.sin(rad) * dist
            hit_points[tid] = (ix, iy,
                               hit_points.get(tid, (0, 0, 0))[2] + pdmg)
            if use_3d and end3 is not None:
                wound_hits.append((
                    tid, end3[0] / K_3D, -end3[2] / K_3D,
                    P.pack_wound(end3[1], zone, st.get("weapon", DEFAULT_WEAPON)),
                ))

        # One hit event per victim, carrying the damage that actually landed
        # across all pellets -- so a multi-pellet blast shows one total rather
        # than one floater per pellet.
        any_hit = False
        for tid, (ix, iy, dmg) in hit_points.items():
            any_hit = True
            self.damage(tid, dmg, killer_id=st["id"],
                        headshot=(tid in head_hits))
            if tid in head_hits:
                self.events.append([P.EV_HEADSHOT, st["id"], tid, dmg, ix, iy])
            if not self.players.get(tid, {}).get("dead"):
                self.events.append([P.EV_HIT, st["id"], tid, dmg, ix, iy])
        for tid, wx_px, wy_px, packed in wound_hits:
            self.events.append([P.EV_WOUND, st["id"], tid, packed,
                                wx_px, wy_px])
        if use_3d and end3_best is not None:
            self.events.append([
                P.EV_SHOT, st["id"],
                P.pack_shot(st.get("weapon", DEFAULT_WEAPON), end3_best[1], any_hit),
                P.pack_pitch(base_pitch),
                end3_best[0] / K_3D,
                -end3_best[2] / K_3D,
            ])

        # View-only: tells the renderer a shot happened, and by whom. Must
        # never influence the authoritative outcome, or a missing visual
        # would change who won the fight. The shooter id is what lets the
        # local view recoil on its own gunfire without shaking the screen
        # every time a remote player pulls the trigger.
        shot = (st["x"], st["y"], st["angle"], best_dist or stats["range"],
                st["id"], any_hit)
        self.last_shot = shot
        self.shots.append(shot)
        self.shots_3d.append((
            st["x"], st["y"], st["angle"], base_pitch,
            best_dist or stats["range"], st["id"], any_hit,
            bool(head_hits), end3_best, tuple(pellet_ends3)))

    # ── damage ──

    def damage(self, victim_id, amount, killer_id=None, headshot=False,
               weapon=None):
        """Apply damage. Returns True if this killed them.

        ``weapon`` names the kill when it was not the gun the killer holds.

        Armour soaks two thirds of incoming damage while it lasts, which is
        what makes the armour pickups worth leaving cover for: they convert a
        60-damage burst that would kill you into 20.
        """
        st = self.players.get(victim_id)
        if st is None or st["dead"]:
            return False
        # Spawn protection is the only thing between a respawn and an
        # instant second death.
        if self.rules.protection_flag(victim_id, self.tick):
            return False
        amount = int(amount)
        raw_dmg = amount
        armour = st.get("armour", 0)
        if armour > 0:
            soaked = min(armour, amount - amount // 3)
            st["armour"] = max(0, armour - soaked)
            amount -= soaked
        if killer_id is not None and killer_id != victim_id:
            self.rules.record_damage(killer_id, victim_id, raw_dmg, self.tick)
            # Telemetry counts HP actually removed (post-soak, capped at
            # what the victim had), not raw incoming - overkill is not damage.
            dealt = max(0, min(int(amount), int(st.get("hp", 0))))
            if dealt:
                dd = self.rules.__dict__.setdefault("damage_dealt", {})
                dd[killer_id] = dd.get(killer_id, 0) + dealt
        st["hp"] -= amount
        if st["hp"] > 0:
            return False
        st["hp"] = 0
        st["dead"] = True
        self._drop_weapon_on_death(st)
        if self.defusal is not None:
            kill_wpn = weapon if weapon is not None else (
                self.players.get(killer_id) or {}).get("weapon", DEFAULT_WEAPON)
            self.defusal.on_player_killed(self, killer_id, victim_id, kill_wpn)
        if killer_id is not None and killer_id != victim_id:
            victim_streak = int(self.rules.streaks.get(victim_id, 0))
            killer = self.players.get(killer_id) or {}
            kill_wpn = weapon if weapon is not None else killer.get("weapon", DEFAULT_WEAPON)
            self.events.append([P.EV_KILL, killer_id, victim_id,
                                kill_wpn,
                                st["x"], st["y"]])
            if getattr(self, "warmup", False):
                # Warmup skirmish: death counts for feedback only - no score,
                # no round end; respawn quickly via the warmup branch above.
                self.rules.respawn[victim_id] = self.tick + 90
                self.rules.streaks[victim_id] = 0
            elif self.rules.kill(killer_id, victim_id, self.tick,
                               headshot=bool(headshot)):
                self.finished = True
            new_streak = int(self.rules.streaks.get(killer_id, 0))
            if new_streak in STREAK_MILESTONES:
                self.events.append([P.EV_STREAK, killer_id, new_streak, 0,
                                    st["x"], st["y"]])
            elif victim_streak >= STREAK_MILESTONES[0]:
                self.events.append([P.EV_STREAK, killer_id, victim_streak, 1,
                                    st["x"], st["y"]])
            for aid in self.rules.collect_assists(killer_id, victim_id, self.tick):
                self.events.append([P.EV_ASSIST, aid, victim_id, killer_id,
                                    st["x"], st["y"]])
        else:
            # No killer (a hazard): still honour the respawn timer.
            self.rules.streaks[victim_id] = 0
            self.rules.respawn[victim_id] = self.tick + RESPAWN_TICKS
        return True

    # ── output ──

    def snapshot_entities(self):
        """Wire entities for every player, dead ones included.

        Dead players must stay in the snapshot so the client can play the
        death and then the respawn. Dropping them would make a corpse
        simply blink out of existence.
        """
        ents = []
        for st in self.players.values():
            pid = st["id"]
            flags = self.rules.protection_flag(pid, self.tick)
            # F_FIRING drives the muzzle flash on remote players, so a
            # client can see that someone is shooting without the host
            # having to send bullet positions.
            if st.get("muzzle", 0) > 0:
                flags |= P.F_FIRING
            if st.get("reload", 0) > 0:
                flags |= P.F_RELOADING
            ents.append(P.make_entity(
                pid,
                P.ENT_PLAYER if pid == self.session.local_id else P.ENT_REMOTE,
                st["x"], st["y"], st["angle"], max(0, st["hp"]),
                (P.PS_DEAD if st["dead"] else
                 P.PS_MELEE if st.get("melee", 0) > 0 else
                 P.PS_RELOADING if st.get("reload", 0) > 0 else
                 P.PS_SHOOTING if st.get("muzzle", 0) > 0 else
                 P.PS_MOVING if st.get("moving") else P.PS_IDLE),
                st.get("weapon", DEFAULT_WEAPON), flags,
                # The ack is per-player, so a client can reconcile its own
                # position without trusting anybody else's.
                st.get("ack", P.ACK_NONE)))
        return ents

    def scoreboard(self):
        return self.rules.scoreboard()

    def pickup_state(self):
        """Pickups as [(x, y, kind, value, ready_at)] for the client's view.

        Sent with the snapshot so a joiner sees the same respawn timers the
        host is running, instead of drawing a health pack that has already
        been taken.
        """
        out = [(pk["x"], pk["y"], pk["kind"], pk["value"], pk["ready_at"])
               for pk in self.pickup_items]
        for drop in self.dropped_pickups:
            if drop["expires_at"] > self.tick:
                out.append((drop["x"], drop["y"], "drop", drop["value"], 0))
        return out

    def respawn_state(self):
        """Seconds left on each dead player's respawn timer, keyed by slot.

        Published so a client can run its own countdown between these 2 Hz
        packets instead of freezing between them. Only players who are
        actually waiting appear: a player whose timer has expired is about to
        be back and must not be drawn as "respawning in 0".
        """
        out = {}
        if getattr(self, "defusal", None) is not None:
            return out
        for pid, at in self.rules.respawn.items():
            if pid in self.rules.suspended:
                continue
            left = (at - self.tick) / float(P.TICK_RATE)
            if left > 0.0:
                out[str(pid)] = left
        return out

    def match_state(self):
        """Everything the client cannot infer from entities alone.

        Scoreboard, mode, clock and phase ride in one small packet so the HUD
        never has to guess at a rule the host owns.
        """
        rules = self.rules
        # Suspended players remain on the board for their short reconnect
        # grace period, so keep their name/loadout visible even though they
        # are temporarily absent from the live entity snapshot.
        suspended_players = getattr(self, "suspended_players", {})
        roster_players = dict(self.players)
        roster_players.update(suspended_players)
        # Headless tools construct ArenaSim via __new__ and set only the fields
        # they need, so tolerate a missing defusal slot here.
        df = getattr(self, "defusal", None)
        if df is not None:
            remaining = df.clock_ticks(self.tick)
        elif rules.phase == "overtime":
            remaining = max(0, rules.phase_until - self.tick)
        else:
            remaining = max(0, ROUND_TICKS - (self.tick - self.round_started))
        out = {
            "mode": rules.mode,
            "phase": rules.phase,
            "overtime": rules.phase == "overtime",
            "round": df.round_num if df is not None else rules.round,
            "clock": remaining,
            "winner": rules.winner,
            # Included HERE rather than only in the host's caller: this is
            # the packet's only source of truth for scores, and building it in
            # two places meant a client-driven path sent a board of None.
            "scoreboard": rules.scoreboard(),
            "assists": {str(p): int(v) for p, v in rules.assists.items() if v},
            "streaks": {str(p): int(v) for p, v in rules.streaks.items() if v},
            "teams": {str(p): rules.team_of(p) for p in rules.teams},
            "team_scores": ({
                str(TEAM_IPA): df.round_scores[TEAM_IPA],
                str(TEAM_KRAP): df.round_scores[TEAM_KRAP],
            } if df is not None else {
                str(TEAM_IPA): rules.team_score(TEAM_IPA),
                str(TEAM_KRAP): rules.team_score(TEAM_KRAP),
            }),
            "pickups": self.pickup_state(),
            # What each player is carrying, so a client can grey out the
            # weapon it has not picked up instead of pressing a key that
            # the host is going to refuse.
            "carry": {str(p): list(owned_weapons(st))
                      for p, st in roster_players.items()},
            "ammo": {str(p): st.get("ammo", 0)
                     for p, st in roster_players.items()},
            "reserve": {str(p): _weapon_reserve(st, st.get("weapon", DEFAULT_WEAPON))
                        for p, st in roster_players.items()},
            "armour": {str(p): int(st.get("armour", 0))
                       for p, st in roster_players.items()},
            # First-to target for the KRAP-terminal scoreboard strip. The
            # client cannot infer it from kills alone, and the host owns it.
            "score_limit": rules.score_limit,
            # Authoritative map key, so a client can adopt a host map/mode
            # switch from ordinary state packets instead of only the assign
            # packet that seats it. getattr: __new__ sims may lack the slot.
            "map_name": getattr(self, "map_name", "") or "",
            # Postmatch telemetry (additive, bounded at the wire): headshot
            # kills, best streak, damage dealt per slot, plus the Defusal
            # plant/defuse counts. Missing tables on hand-built sims simply
            # publish as empty - never an AttributeError on the rules packet.
            "telemetry": {
                str(p): {
                    "hs": _published_int(
                        getattr(rules, "headshot_kills", {}).get(p, 0),
                        0, 100000),
                    "best": _published_int(
                        getattr(rules, "best_streaks", {}).get(p, 0),
                        0, 100000),
                    "dmg": _published_int(
                        getattr(rules, "damage_dealt", {}).get(p, 0),
                        0, 100000000),
                }
                for p in set(getattr(rules, "headshot_kills", {}))
                | set(getattr(rules, "best_streaks", {}))
                | set(getattr(rules, "damage_dealt", {}))
                if getattr(rules, "headshot_kills", {}).get(p, 0)
                or getattr(rules, "best_streaks", {}).get(p, 0)
                or getattr(rules, "damage_dealt", {}).get(p, 0)
            },
            "plants": ({str(p): _published_int(v, 0, 100000)
                        for p, v in getattr(df, "plants", {}).items()}
                       if df is not None else {}),
            "defuses": ({str(p): _published_int(v, 0, 100000)
                         for p, v in getattr(df, "defuses", {}).items()}
                        if df is not None else {}),
            "intermission_expired": bool(
                getattr(self, "intermission_expired", False)),
            # Who each slot IS. Entities carry a slot id and nothing else, so
            # without this the kill feed, the name tags and the scoreboard all
            # have to invent a label -- which is exactly how eight anonymous
            # colour swatches ended up being the whole player list.
            "names": {str(pid): (st.get("nick") or P.default_name(pid))
                      for pid, st in roster_players.items()},
            # Who each slot LOOKS like. Rides with names because it answers the
            # same question the HUD asks every time it draws a sprite, and on
            # the same 2 Hz packet -- cosmetics cannot change mid-round, so
            # putting them on the 20 Hz snapshot would be dead weight.
            "looks": {str(pid): (st.get("look") or appearance.DEFAULT)
                      for pid, st in roster_players.items()},
            # Which session this state belongs to, so a client's payout log can
            # tell a new match from a host restart of an old one.
            "match_id": self.match_id,
            # Dead players' remaining respawn time, so death has a beat with
            # something in it instead of the sprite just going dim.
            "respawn": self.respawn_state(),
            # Who is down RIGHT NOW, independent of their countdown. The
            # respawn table above cannot carry this: it lists only slots whose
            # timer still has seconds on it, so a player killed by a hazard
            # that grants no wait, or one whose timer expired a tick before the
            # snapshot caught their PS_DEAD bit, is simply absent -- and a body
            # keyed on absence disappears from the floor while the corpse is
            # still plainly visible to everyone else.
            # get() rather than st["dead"] for the same reason the rows above
            # use it: a seat that has not been through add_player yet carries
            # no death flag, and inventing one must never take the whole rules
            # packet -- and with it every corpse on the board -- down.
            "dead": [pid for pid, st in self.players.items()
                     if st.get("dead")],
        }
        util = getattr(self, "utility", None)
        if util is not None:
            u_wire = util.to_wire(self.tick)
            if u_wire:
                out["util"] = u_wire
        if df is not None:
            out["defusal"] = df.to_wire(self)
        return out

# ── Client-side prediction ──────────────────────────────────────────────
# Before this, the client drew its own character from the same 100 ms-behind
# interpolation buffer as everybody else. So your own movement was always a
# frame-and-a-half late, the crosshair aimed from where you USED to be, and
# on any real connection the whole thing felt like wading through syrup.
#
# The fix is the standard one: apply your own input locally the instant you
# send it, keep the unacknowledged inputs, and when the host's authoritative
# position arrives, snap to it and replay everything after the ack. Under
# normal latency the replay reproduces your own prediction exactly, so the
# correction is zero and nothing visibly moves.


class Predictor(object):
    """Client-side prediction and reconciliation for the local player.

    Headless and pygame-free apart from ``step_move``'s rect maths, so a
    whole prediction/replay cycle can be tested without a display -- which is
    the only way to pin down the failure mode where it permanently
    rubber-bands.
    """

    # Inputs held for replay. One second is far more than any plausible
    # round trip; the cap is a safety net against a client that stops
    # receiving snapshots entirely.
    MAX_PENDING = 64

    def __init__(self, walls, speed=5.0, sprint_speed=8.2):
        self.walls = walls
        self.speed = float(speed)
        self.sprint_speed = float(sprint_speed)
        self.x = 0.0
        self.y = 0.0
        self.angle = 0.0
        # Set once the first authoritative snapshot arrives. Before that there
        # is nothing to predict FROM, and guessing an origin is exactly how a
        # joiner ends up stuck inside geometry.
        self.seeded = False
        self.dead = False
        # (seq, mx, my, angle, sprinting) in send order.
        self.pending = []
        # Last correction, in px. Exposed so a dev overlay can show whether
        # prediction is working; a large persistent value means the two
        # sides disagree, which is a bug rather than just lag.
        self.error = 0.0

    def _speed_for(self, sprinting, move_mul, ads=False, local_move=False):
        if self.dead:
            return 0.0
        speed = (self.sprint_speed if sprinting
                 else self.speed * move_mul * (ADS_MOVE_MUL if ads else 1.0))
        if local_move:
            speed *= MOVE_3D_MUL
        return speed

    def apply(self, mx, my, angle, sprinting, move_mul=1.0,
              local_move=False, ads=False):
        """Advance the predicted position one tick. Does not record history."""
        if angle is not None:
            self.angle = angle % 360.0
        self.x, self.y = step_move(
            self.x, self.y, mx, my,
            self._speed_for(sprinting, move_mul, ads, local_move),
            self.walls, angle=self.angle, local_move=local_move)

    def push(self, seq, mx, my, angle, sprinting=False, move_mul=1.0,
             local_move=False, ads=False):
        """Record an input as sent and predict it immediately."""
        if self.dead:
            return
        self.pending.append((seq, mx, my, angle, bool(sprinting), move_mul,
                             bool(local_move), bool(ads)))
        if len(self.pending) > self.MAX_PENDING:
            del self.pending[:len(self.pending) - self.MAX_PENDING]
        self.apply(mx, my, angle, sprinting, move_mul, local_move, ads)

    def reconcile(self, ax, ay, aangle, ack=P.ACK_NONE, dead=False):
        """Adopt the host's state and replay everything it has not seen.

        Returns the size of the correction in px. A large one that persists
        across snapshots means prediction has diverged from the host, which
        is a bug -- but it is corrected either way, never accumulated.
        """
        ax, ay = float(ax), float(ay)
        dead = bool(dead)
        if not self.seeded:
            self.x, self.y, self.angle = ax, ay, float(aangle) % 360.0
            self.seeded = True
            self.dead = dead
            self.pending = []
            self.error = 0.0
            return 0.0
        was_dead = self.dead
        ex, ey = ax - self.x, ay - self.y
        self.error = math.hypot(ex, ey)
        self.x, self.y, self.dead = ax, ay, dead
        self.angle = float(aangle) % 360.0
        if dead or was_dead != dead:
            # Death and respawn are discontinuous host teleports; never replay
            # pre-death or death-screen inputs across the transition.
            self.pending = []
            return self.error
        if ack != P.ACK_NONE:
            self.pending = [p for p in self.pending if _seq_after(p[0], ack)]
        for row in self.pending:
            local_m = row[6] if len(row) > 6 else False
            ads_f = row[7] if len(row) > 7 else False
            self.apply(row[1], row[2], row[3], row[4], row[5], local_m, ads_f)
        return self.error


def _seq_after(seq, ack):
    """True if ``seq`` is strictly newer than ``ack``.

    Sequences are 32-bit and wrap, so a plain ``>`` breaks exactly once per
    wrap and then every pending input looks acked forever -- the player
    freezes and stays frozen. Comparing modulo half the range is the
    standard wrap-safe form.
    """
    return 0 < ((seq - ack) & 0xFFFFFFFF) < 0x80000000


def entity_ack(ent):
    """The ack from an entity tuple, or ACK_NONE if it is absent.

    Snapshots from a peer on an older build are nine fields wide and carry no
    ack at all, and parse_snapshot deliberately accepts them. Reading ent[9]
    directly would crash the render loop on exactly the packet we went out of
    our way to keep working.
    """
    return ent[9] if len(ent) > 9 else P.ACK_NONE


def _aim(dx, dy):
    return math.degrees(math.atan2(dy, dx)) % 360.0

# ── Hitscan ────────────────────────────────────────────────────────────
# Back-compat aliases for the single-weapon arena. They now READ the pistol
# out of WEAPONS rather than restating it, because two copies of the same
# number is exactly how a balance change ends up applied to one weapon and
# not the other. Tests and headless tools that still say WEAPON_DAMAGE keep
# working and keep meaning "the pistol".
WEAPON_DAMAGE = WEAPONS[DEFAULT_WEAPON]["damage"]
WEAPON_RANGE = WEAPONS[DEFAULT_WEAPON]["range"]
FIRE_COOLDOWN_TICKS = WEAPONS[DEFAULT_WEAPON]["cooldown"]
MAG_SIZE = WEAPONS[DEFAULT_WEAPON]["mag"]
RELOAD_TICKS = WEAPONS[DEFAULT_WEAPON]["reload"]
PLAYER_RADIUS = 16.0


def _ray_rect(x, y, dx, dy, rect):
    """Distance along the ray to the rect, or None if it misses.

    Slab method, written out rather than reusing weapons._wall_blocks_line
    because we need the DISTANCE to the nearest wall, not merely whether one
    blocks the line. With only a boolean you cannot tell "the wall stopped
    this shot at my feet" from "the wall is 400 px away", so a player
    standing beside a wall would be shot through it by anything aimed
    slightly past it.
    """
    inv_x = (1.0 / dx) if dx else float("inf")
    inv_y = (1.0 / dy) if dy else float("inf")
    t1 = (rect.left - x) * inv_x
    t2 = (rect.right - x) * inv_x
    t3 = (rect.top - y) * inv_y
    t4 = (rect.bottom - y) * inv_y
    tmin = max(min(t1, t2), min(t3, t4))
    tmax = min(max(t1, t2), max(t3, t4))
    if tmax < 0.0 or tmin > tmax:
        return None
    # tmin < 0 means the ray starts inside the wall. Treat that as an
    # immediate block so nobody can shoot from inside geometry.
    return tmin if tmin >= 0.0 else 0.0


def _ray_circle(x, y, dx, dy, cx, cy, r):
    """Distance along the ray to a circle, or None if it misses."""
    mx, my = cx - x, cy - y
    proj = mx * dx + my * dy
    if proj < 0.0:
        return None
    perp2 = (mx * mx + my * my) - proj * proj
    r2 = r * r
    if perp2 > r2:
        return None
    return proj - math.sqrt(r2 - perp2)


def hitscan(x, y, angle_deg, walls, targets, range_px=WEAPON_RANGE):
    """Trace a shot. Returns (kind, target_id, distance).

    ``targets`` is an iterable of (id, cx, cy). The nearest thing along the
    ray wins -- walls included -- so you cannot shoot through cover. That is
    the single most important rule in a shooter: if it is wrong, the game is
    not a shooter.
    """
    rad = math.radians(angle_deg)
    dx, dy = math.cos(rad), math.sin(rad)
    best_t = float(range_px)
    hit = ("none", None, best_t)
    for w in walls:
        t = _ray_rect(x, y, dx, dy, w)
        if t is not None and t < best_t:
            best_t, hit = t, ("wall", None, t)
    for (tid, cx, cy) in targets:
        t = _ray_circle(x, y, dx, dy, cx, cy, PLAYER_RADIUS)
        if t is not None and t < best_t:
            best_t, hit = t, ("player", tid, t)
    return hit


def _ray_aabb3(ox, oy, oz, dx, dy, dz, x0, y0, z0, x1, y1, z1):
    """3D ray vs axis-aligned box -> distance t >= 0, or None."""
    tmin, tmax = 0.0, 1e9
    for o, d, lo, hi in ((ox, dx, x0, x1), (oy, dy, y0, y1), (oz, dz, z0, z1)):
        if abs(d) < 1e-9:
            if o < lo or o > hi:
                return None
        else:
            inv = 1.0 / d
            t1 = (lo - o) * inv
            t2 = (hi - o) * inv
            if t1 > t2:
                t1, t2 = t2, t1
            if t1 > tmin:
                tmin = t1
            if t2 < tmax:
                tmax = t2
            if tmin > tmax:
                return None
    return tmin if tmax >= 0.0 else None


def _ray_sphere3(ox, oy, oz, dx, dy, dz, cx, cy, cz, r):
    """3D ray vs sphere -> distance t > 0, or None."""
    mx, my, mz = ox - cx, oy - cy, oz - cz
    b = mx * dx + my * dy + mz * dz
    c = mx * mx + my * my + mz * mz - r * r
    disc = b * b - c
    if disc < 0.0:
        return None
    s = math.sqrt(disc)
    t = -b - s
    if t < 0.0:
        t = -b + s
    return t if t > 0.0 else None

# Standing player hit spheres in metres above the floor.
# Level fire at EYE_H_3D (1.48 m) strikes chest (0.87..1.53 m), not head (1.50..1.82 m).
_SPHERES_3D = (
    (1.20, 0.33, "chest"),
    (1.66, 0.16, "head"),
    (0.74, 0.28, "pelvis"),
    (0.32, 0.26, "legs"),
)


def hitscan3d(x, y, angle_deg, pitch_deg, walls, cover, targets,
              range_px=WEAPON_RANGE, eye_h=EYE_H_3D,
              windows=None, props=None):
    """Full 3D hitscan against walls, waist cover, windows, props, floor and body spheres.

    Returns ``(kind, target_id, dist_px, zone, end3)`` where ``end3`` is the
    world-space impact point ``(wx, wy, wz)`` in metres.
    """
    k = K_3D
    ox, oy, oz = float(x) * k, float(eye_h), -float(y) * k
    ar = math.radians(angle_deg)
    pr = math.radians(pitch_deg)
    cp = math.cos(pr)
    dx, dy, dz = math.cos(ar) * cp, math.sin(pr), -math.sin(ar) * cp
    best_t = float(range_px) * k
    hit_kind, hit_id, hit_zone = "none", None, "chest"
    if dy < -1e-5:
        tf = -oy / dy
        if 0.0 < tf < best_t:
            best_t, hit_kind = tf, "floor"
    for w in walls:
        t = _ray_aabb3(ox, oy, oz, dx, dy, dz,
                       w.left * k, 0.0, -w.bottom * k,
                       w.right * k, WALL_H_3D, -w.top * k)
        if t is not None and t < best_t:
            best_t, hit_kind = t, "wall"
    for c in cover or ():
        t = _ray_aabb3(ox, oy, oz, dx, dy, dz,
                       c.left * k, 0.0, -c.bottom * k,
                       c.right * k, COVER_H_3D, -c.top * k)
        if t is not None and t < best_t:
            best_t, hit_kind = t, "wall"
    for w in windows or ():
        # Lower sill (0..WINDOW_SILL_H_3D) and upper lintel (WINDOW_HEAD_H_3D..WALL_H_3D)
        for y0, y1 in ((0.0, WINDOW_SILL_H_3D), (WINDOW_HEAD_H_3D, WALL_H_3D)):
            t = _ray_aabb3(ox, oy, oz, dx, dy, dz,
                           w.left * k, y0, -w.bottom * k,
                           w.right * k, y1, -w.top * k)
            if t is not None and t < best_t:
                best_t, hit_kind = t, "wall"
    for b6 in props or ():
        t = _ray_aabb3(ox, oy, oz, dx, dy, dz, *b6)
        if t is not None and t < best_t:
            best_t, hit_kind = t, "wall"
    for (tid, tx_px, ty_px) in targets:
        tx, tz = float(tx_px) * k, -float(ty_px) * k
        for cy, rad, zone in _SPHERES_3D:
            t = _ray_sphere3(ox, oy, oz, dx, dy, dz, tx, cy, tz, rad)
            if t is not None and t < best_t:
                best_t, hit_kind, hit_id, hit_zone = t, "player", tid, zone
    end3 = (ox + dx * best_t, oy + dy * best_t, oz + dz * best_t)
    return hit_kind, hit_id, best_t / k, hit_zone, end3
