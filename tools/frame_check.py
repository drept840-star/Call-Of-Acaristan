#!/usr/bin/env python3
"""FRAME CHECK - does every playable scene fit its frame budget?

    python tools/frame_check.py [scene ...|all] [--frames=300] [--budget=16.7]
                                [--window] [--fight] [--quality=3]

Runs the real game loop for each scene in its own process, one at a time, and
prints the work per frame WITHOUT the pacer's sleep. PASS = p99 within the
budget. The first 90 frames (loading, warm-up) are skipped, the frame governor
is off, and saves/settings are sandboxed. ``--window`` opens a real window, so
the final present is counted too. ``--fight`` holds fire and strafes.
Not a CI gate: close heavy programs first and believe a result only twice.
"""
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP = 90
MAX_S = 40.0

SCENES = {
    "m0": "--dev-mission0", "walk": "--dev-walk", "m1": "--dev-m1-game",
    "m2": "--dev-mission2-game", "m2-sniper": "--dev-mission2-sniper",
    "m3": "--dev-mission3-game", "m3-comms": "--dev-mission3-comms",
    "m3-archives": "--dev-mission3-archives", "m3-kill": "--dev-mission3-kill-order",
    "m4": "--dev-mission4-game", "m4-station": "--dev-mission4-station",
    "m4-tower": "--dev-mission4-tower",
    "m5-hq": "--dev-mission5-hq", "m5": "--dev-mission5-game",
    "m5-print": "--dev-mission5-printworks", "m5-tunnel": "--dev-mission5-tunnel",
    "m6": "--dev-mission6-game", "m6-crossing": "--dev-mission6-crossing",
    "m6-rail": "--dev-mission6-rail", "yard": "--dev-mission6-yard",
    "train": "--dev-mission6-3d",
    "m7-chores": "--dev-mission7-chores", "raid": "--dev-mission7-raid",
    "raid-w3": "--dev-mission7-raid-w3",
    "trap": "--dev-mission8-trap", "kill": "--dev-mission8-kill",
    "chase": "--dev-mission8-chase", "mansion": "--dev-mission8-mansion",
    "helipad": "--dev-mission8-helipad", "flight": "--dev-mission8-flight",
    "flight-road": "--dev-mission8-flight-road", "ridge": "--dev-mission8-ridge",
}


def child(flag, frames, budget, quality, fight):
    os.chdir(ROOT)
    sys.path.insert(0, os.path.join(ROOT, "src"))
    sys.argv = ["app.py", flag]
    import pygame
    from core import frame_pacer
    from core.user_settings import SETTINGS
    rows, t0 = [], time.perf_counter()
    if fight:
        real_keys = pygame.key.get_pressed

        class Keys:
            def __init__(self, base, held):
                self._b, self._h = base, held

            def __getitem__(self, k):
                return True if k == self._h else self._b[k]
        pygame.mouse.get_pressed = lambda *a, **k: (len(rows) % 20 < 16, False, False)
        pygame.key.get_pressed = lambda: Keys(
            real_keys(), pygame.K_a if len(rows) // 45 % 2 else pygame.K_d)
    real_wait = frame_pacer.Pacer.wait

    def wait(self):
        now = time.perf_counter()
        rows.append((now - self._wake) * 1000.0)
        SETTINGS.quality_3d = quality
        if len(rows) >= frames + SKIP or now - t0 > MAX_S:
            pygame.event.post(pygame.event.Event(pygame.QUIT))
        return real_wait(self)

    frame_pacer.Pacer.wait = wait
    try:
        import app  # noqa: F401  (runs the game)
    except SystemExit:
        pass
    w = sorted(rows[SKIP:])
    if len(w) < 60:
        print("FRAME_CHECK too few frames (%d)" % len(w))
        return
    from engine3d import gl_available
    pick = lambda q: w[min(len(w) - 1, int(q * len(w)))]
    print("FRAME_CHECK med %5.1f  p95 %5.1f  p99 %5.1f  max %5.1f ms  over %3d/%d  %s%s" % (
        pick(0.5), pick(0.95), pick(0.99), w[-1], sum(x > budget for x in w), len(w),
        "PASS" if pick(0.99) <= budget else "FAIL", "" if gl_available() else " (NO GPU)"))


def main():
    opts = dict(a[2:].split("=", 1) if "=" in a else (a[2:], "1")
                for a in sys.argv[1:] if a.startswith("--"))
    names = [a for a in sys.argv[1:] if not a.startswith("--")] or ["all"]
    if names == ["all"]:
        names = list(SCENES)
    bad = [n for n in names if n not in SCENES]
    if bad:
        print("unknown scene %s; choose from: all %s" % (bad, " ".join(SCENES)))
        return 2
    frames, budget = int(opts.get("frames", 300)), float(opts.get("budget", 16.7))
    quality, fight = int(opts.get("quality", 3)), "fight" in opts
    env = dict(os.environ, ACA_SAVE_SUFFIX="_framecheck", SDL_AUDIODRIVER="dummy")
    env.setdefault("ACA_PERF_GOV", "0")
    if "window" not in opts:
        env["SDL_VIDEODRIVER"] = "dummy"
    failed = 0
    for name in names:
        code = "import sys; sys.path.insert(0, %r); import frame_check as f; f.child(%r, %d, %r, %d, %r)" % (
            os.path.join(ROOT, "tools"), SCENES[name], frames, budget, quality, fight)
        try:
            p = subprocess.run([sys.executable, "-c", code], env=env, cwd=ROOT, capture_output=True,
                               text=True, errors="replace", timeout=MAX_S + 30)
            line = [x for x in p.stdout.splitlines() if x.startswith("FRAME_CHECK")]
            out = line[-1][12:] if line else "NO RESULT: " + (p.stderr.strip().splitlines() or ["?"])[-1][:140]
        except subprocess.TimeoutExpired:
            out = "NO RESULT: timeout"
        failed += "PASS" not in out
        print("%-12s %s" % (name, out), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
