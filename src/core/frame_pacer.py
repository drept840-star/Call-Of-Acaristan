"""Frame pacing for the 60 Hz fixed-step loop.

The sim advances in whole 1/60 s steps and the renderer does not
interpolate, so a frame that does not span a whole number of steps judders:
a 28 ms 2.5D frame runs 2, 2, 1, 2, 1 steps and the world lurches. And
``pygame.time.Clock.tick(60)`` waits 16 ms (62.5 fps), which drops a step
every 25th frame even in 2D.

The pacer holds a tight 60 fps when frames fit, lets moderate overruns
(~42-59 fps) run free on the accumulator instead of sleeping them down to
30 fps, and only locks to steady 30 fps (2 steps/frame) when sustained frame
times fall into the heavy <41 fps lurch zone, with hysteresis to climb back.
A frame that overruns re-anchors and returns its real duration.
"""
import time

STEP = 1.0 / 60
MAX_N = 1           # never lock down to 30 fps; render interpolation smooths 45-59 fps
MARGIN = 0.001      # headroom a frame's work must leave inside its budget
LATE = 0.002        # a wake this far past the deadline counts as an overrun
DROP_WORK = 0.0245  # ~41 fps: only lock to 30 fps once frames enter the heavy 2/1 judder zone
RECOVER_WORK = 0.0215  # ~46.5 fps: hysteresis threshold to climb back out of 30 fps
STALL_WORK = 0.25   # ignore OS stalls / scene loads / window drags in adaptation
SPIN_GUARD = 0.0025 # sleep up to 2.5 ms early and spin the tail to absorb OS wakeup jitter
UP = 10.0           # net slow frames (each fast one pays back half) before 30 fps
DOWN = 30           # net fast frames (~1 s at 30 fps) before climbing back
DOWN_COST = 2       # fast frames one slow frame takes back

_REAL_CLOCK = time.perf_counter
_REAL_SLEEP = time.sleep


class Pacer(object):
    def __init__(self, clock=time.perf_counter, sleep=time.sleep):
        self._clock, self._sleep = clock, sleep
        _android = False
        try:
            from mobile import is_android as _is_android
            _android = _is_android()
        except Exception:
            pass
        # Disable busy-spin tail on Android so mobile SoCs sleep cleanly
        # instead of pinning a big core and triggering thermal throttling.
        self._precise = (clock is _REAL_CLOCK and sleep is _REAL_SLEEP and not _android)
        self._base_n = 1
        self.n = 1
        self._period = STEP
        self._t = self._wake = clock()
        self._up = 0.0
        self._down = 0

    def set_target_fps(self, fps: int) -> None:
        """Set target presentation cadence: 60 Hz (base_n=1) or 30 Hz battery mode (base_n=2).

        At 30 Hz each presented frame advances 2 fixed 60 Hz simulation steps so
        gameplay physics stay 100% real-time while halving GPU/readback work and
        preventing 90/120/144 Hz panels from spinning needlessly.
        """
        want = 2 if int(fps) <= 30 else 1
        if want != self._base_n:
            self._base_n = want
            self.n = want
            self._up = 0.0
            self._down = 0

    def target_fps(self) -> int:
        return 30 if self._base_n >= 2 else 60

    def set_screen_hz(self, hz):
        """Present ``hz`` frames a second between the 60 Hz game steps (0 = one per step).

        Only for scenes that blend their picture (``core.smoothing``): frames
        then no longer span whole steps. Slower frames run free, as at 60."""
        self._period = 1.0 / hz if hz else STEP

    def _adapt(self, work):
        if work > STALL_WORK:
            return
        max_n = max(MAX_N, self._base_n)
        if self.n <= self._base_n:
            if work >= DROP_WORK and self.n < max_n:
                self._down = 0
                self._up += 1.0
                if self._up >= UP:
                    self.n, self._up = self.n + 1, 0.0
            else:
                # a lone spike every so often never drops the rate
                self._up = max(0.0, self._up - 0.5)
            return
        if work < RECOVER_WORK:
            self._up = 0.0
            self._down += 1
            if self._down >= DOWN:
                self.n, self._down = max(self._base_n, self.n - 1), 0
        elif work >= DROP_WORK:
            # each slow frame costs two fast ones: recovers quickly once load eases
            self._down = max(0, self._down - DOWN_COST)
        else:
            # inside the 41-46.5 fps hysteresis band: hold steady without flapping
            self._down = max(0, self._down - 1)

    def wait(self):
        """Once per frame, before the update: sleep until the frame is due and
        return its dt in seconds."""
        now = self._clock()
        self._adapt(now - self._wake)
        due = self._t + self.n * self._period
        if now < due:
            rem = due - now
            if self._precise:
                if rem > SPIN_GUARD:
                    self._sleep(rem - SPIN_GUARD)
                    now = self._clock()
                _stalls = 0
                while now < due:
                    prev = now
                    now = self._clock()
                    if now <= prev:
                        _stalls += 1
                        if _stalls >= 64:
                            break
                    else:
                        _stalls = 0
            else:
                self._sleep(rem)
                now = self._clock()
        if now - due > LATE:
            due = now
            dt = due - self._t
        else:
            dt = self.n * self._period
        self._t, self._wake = due, now
        return dt
