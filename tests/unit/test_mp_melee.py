"""Host-side gun-butt melee in the arena and the wire field that asks for it.

Run: python -m unittest tests.unit.test_mp_melee -v
"""
import unittest

from tests.unit import _helpers  # noqa: F401 (src path and headless SDL)

from missions import arena as AR
from net import protocol as P
from net.match import MatchSession

LANE_Y = 5 * 64 + 32            # a clear row of the Yard


class _Sink:
    def __init__(self):
        self.sent = []

    def _send(self, obj):
        self.sent.append(obj)
        return True


class ArenaMeleeTests(unittest.TestCase):
    def setUp(self):
        self.sess = MatchSession(_Sink(), is_host=True, local_id=0)
        self.sim = AR.ArenaSim(self.sess, AR.ARENA_YARD, score_limit=99)
        self.a = self._add(0, 400.0, 0.0)
        self.b = self._add(1, 450.0, 180.0)     # face to face, 50 px apart
        self.seq = 0
        self.events = []

    def _add(self, pid, x, angle):
        self.sim.add_player(pid, "P%d" % pid)
        st = self.sim.players[pid]
        st.update(x=x, y=float(LANE_Y), angle=angle)
        self.sim.rules.spawned_at[pid] = -AR.SPAWN_PROTECT_TICKS - 1
        return st

    def _tick(self, n=1, **first):
        for i in range(n):
            self.seq += 1
            extra = first if i == 0 else {}
            self.sess._accept_input(P.make_input(self.seq, 0, 0, self.a["angle"], **extra), peer_id=0)
            self.sess._accept_input(P.make_input(self.seq, 0, 0, self.b["angle"]), peer_id=1)
            self.sim._step_player(self.a, self.sess.consume_input(0))
            self.sim._step_player(self.b, self.sess.consume_input(1))
            self.sim.tick += 1
            self.events += self.sim.events
            self.sim.events.clear()

    def _state(self, pid):
        return next(e for e in self.sim.snapshot_entities() if e[0] == pid)[6]

    def test_every_gun_can_strike(self):
        for wid in AR.WEAPONS:
            with self.subTest(P.WPN_NAMES[wid]):
                self.a.update(weapon=wid, ammo=0, reload=0, melee_cd=0, melee=0)
                self.b.update(hp=AR.MAX_HP, armour=0)
                self._tick(AR.MELEE_TICKS + 2, melee=True)
                self.assertEqual(self.b["hp"], AR.MAX_HP - AR.MELEE_DAMAGE)

    def test_swing_lands_late_and_shows_on_the_wire(self):
        self._tick(1, melee=True)
        self.assertEqual(self._state(0), P.PS_MELEE)
        self.assertEqual(self.b["hp"], AR.MAX_HP)
        self._tick(AR.MELEE_HIT_TICK)
        self.assertEqual(self.b["hp"], AR.MAX_HP - AR.MELEE_DAMAGE)
        kinds = [e[0] for e in self.events]
        self.assertIn(P.EV_HIT, kinds)
        wound = next(e for e in self.events if e[0] == P.EV_WOUND)
        self.assertEqual(P.unpack_wound(wound[3])[2], P.WPN_MELEE)
        self._tick(AR.MELEE_TICKS)
        self.assertEqual(self._state(0), P.PS_IDLE)

    def test_back_strike_kills_through_armour_and_is_credited_to_melee(self):
        self.b.update(angle=0.0, armour=100)
        self._tick(AR.MELEE_TICKS, melee=True)
        self.assertTrue(self.b["dead"])
        kill = next(e for e in self.events if e[0] == P.EV_KILL)
        self.assertEqual(kill[1:4], [0, 1, P.WPN_MELEE])

    def test_misses_behind_out_of_reach_and_through_a_wall(self):
        import pygame
        self.a["angle"] = 180.0
        self._tick(AR.MELEE_COOLDOWN_TICKS + 1, melee=True)
        self.a["angle"] = 0.0
        self.b["x"] = 400.0 + AR.MELEE_REACH + 6.0
        self._tick(AR.MELEE_COOLDOWN_TICKS + 1, melee=True)
        self.b["x"] = 460.0
        self.sim.walls = list(self.sim.walls) + [pygame.Rect(426, LANE_Y - 40, 8, 80)]
        self._tick(AR.MELEE_COOLDOWN_TICKS + 1, melee=True)
        self.assertEqual(self.b["hp"], AR.MAX_HP)

    def test_teammates_and_fresh_spawns_are_safe(self):
        self.sim.rules.spawned_at[1] = self.sim.tick
        self._tick(AR.MELEE_COOLDOWN_TICKS + 1, melee=True)
        self.assertEqual(self.b["hp"], AR.MAX_HP)
        self.sim.rules.spawned_at[1] = -AR.SPAWN_PROTECT_TICKS - 1
        self.sim.rules.mode = AR.MODE_TDM
        self.a["team"] = self.b["team"] = 0
        self._tick(AR.MELEE_COOLDOWN_TICKS + 1, melee=True)
        self.assertEqual(self.b["hp"], AR.MAX_HP)

    def test_cooldown_holds_and_the_gun_is_busy(self):
        self.a.update(ammo=3, reload=40)
        self._tick(1, melee=True)
        self.assertEqual(self.a["reload"], 0)
        for _ in range(AR.MELEE_TICKS - 2):
            self._tick(1, melee=True, buttons=P.F_FIRING | P.F_RELOAD)
        self.assertEqual((self.a["ammo"], self.a["reload"]), (3, 0))
        self.assertEqual(self.b["hp"], AR.MAX_HP - AR.MELEE_DAMAGE)

    def test_wire_round_trip_and_no_replay(self):
        for make, parse in ((lambda: P.make_action(8, melee=True), P.parse_action),
                            (lambda: P.make_input(8, 0, 0, 0, melee=True), P.parse_input)):
            self.assertEqual(parse(P.decode(P.encode(make())))["wmelee"], 1)
        self.assertNotIn("me", P.make_input(8, 0, 0, 0))
        # The UDP input and its reliable mirror carry one sequence number.
        self.sess._accept_input(P.make_input(50, 0, 0, 0, melee=True), peer_id=4)
        self.sess._accept_action(P.make_action(50, melee=True), peer_id=4)
        self.assertEqual(self.sess.consume_input(4).get("wmelee"), 1)
        self.assertNotIn("wmelee", self.sess.consume_input(4) or {})


if __name__ == "__main__":
    unittest.main()
