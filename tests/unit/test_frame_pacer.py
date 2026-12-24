"""core.frame_pacer: whole fixed steps per frame, rate drop on slow frames."""
import unittest

from tests.unit import _helpers  # noqa: F401  (sys.path + headless env)

from core.frame_pacer import Pacer, STEP


class _Fake(object):
    def __init__(self):
        self.t = 0.0

    def clock(self):
        return self.t

    def sleep(self, s):
        self.t += s + 0.0004          # OS sleep overshoots a little


def _run(work, frames):
    f = _Fake()
    p = Pacer(f.clock, f.sleep)
    out = []
    for i in range(frames):
        out.append(p.wait())
        f.t += work(i)
    return p, out


class PacerTest(unittest.TestCase):
    def test_light_frames_run_one_step_each(self):
        p, dts = _run(lambda i: 0.005, 200)
        self.assertEqual(p.n, 1)
        self.assertTrue(all(abs(d - STEP) < 1e-9 for d in dts[1:]))

    def test_slow_frames_never_drop_to_two_steps(self):
        p, dts = _run(lambda i: 0.028, 200)
        self.assertEqual(p.n, 1)
        self.assertTrue(all(d >= STEP - 1e-9 for d in dts[-100:]))

    def test_never_locks_below_60hz_cadence(self):
        p, _ = _run(lambda i: 0.040, 200)
        self.assertEqual(p.n, 1)

    def test_lone_spikes_keep_the_rate(self):
        p, _ = _run(lambda i: 0.09 if i % 30 == 0 else 0.008, 300)
        self.assertEqual(p.n, 1)

    def test_borderline_frames_stay_at_one_step(self):
        p, _ = _run(lambda i: 0.016, 400)
        self.assertEqual(p.n, 1)

    def test_frozen_clock_never_hangs(self):
        p = Pacer(clock=lambda: 10.0, sleep=lambda _s: None)
        p._precise = True
        dt = p.wait()
        self.assertGreaterEqual(dt, 0.0)

    def test_overrun_returns_real_duration(self):
        f = _Fake()
        p = Pacer(f.clock, f.sleep)
        p.wait()
        f.t += 0.2
        self.assertAlmostEqual(p.wait(), 0.2, places=3)   # + the first sleep's overshoot


    def test_screen_rate_runs_between_steps(self):
        from engine.core.clock import Clock
        f, frames = _Fake(), 750
        p, clock, steps, alphas = Pacer(f.clock, f.sleep), Clock(), [], []
        p.set_screen_hz(75)
        t0 = f.t
        for _ in range(frames):
            steps.append(clock.advance(p.wait()))
            alphas.append(clock.alpha)
            f.t += 0.008
        self.assertAlmostEqual(frames / (f.t - t0), 75.0, delta=0.5)
        self.assertAlmostEqual(sum(steps), 600, delta=2)          # still 60 game steps a second
        self.assertEqual(set(steps), {0, 1})
        self.assertTrue(all(0.0 <= a <= 1.0 for a in alphas))

    def test_heavy_frames_at_screen_rate_keep_game_speed(self):
        f = _Fake()
        p = Pacer(f.clock, f.sleep)
        p.set_screen_hz(75)
        total = 0.0
        for _ in range(400):
            total += p.wait()
            f.t += 0.0150                                         # fits 60, not 75
        self.assertAlmostEqual(total, f.t, delta=0.03)

    def test_screen_rate_off_is_60_again(self):
        f = _Fake()
        p = Pacer(f.clock, f.sleep)
        p.set_screen_hz(75)
        p.wait()
        p.set_screen_hz(0)
        self.assertAlmostEqual(p.wait(), STEP, places=9)


if __name__ == "__main__":
    unittest.main()
