"""Mission 8: Vasile's last moment on the bridge over Route 12.

Vasile talks, a word at a time: "Son.", the price (Maru's team walks in blind
without him), then something warm. Biribel aims; once the price has landed the
player pulls the trigger and cuts his line off mid-word.  A man still alive on
his knees leaves the player a choice: fire again, or lower the gun and hear
him finish the word.  Headshots leave none; hesitating leaves it to Bodi, from
the road below.  Whichever way, the scene ends on the handrail: two cups, and
the three shells nobody ever fired.

Lifecycle API: begin / active / update / draw / handle_event / set_paused /
abort / force_finish; on_kill_done exactly once ("shot" or "bodi").
Cuts and performances are ``kill_cine``, blood is ``kill_gore``, the place is
``bridge``.
"""

import bisect
import math

import pygame

from core.config import HEIGHT, WIDTH, audio, font_terminal, font_terminal_small
from core.outfits import OUTFIT_GUARD
from core.state import STATE
from cutscenes import m6fx3d as _fx
from cutscenes import m6world3d as _w
from engine3d import Mesh, POSES, blend, box, clamp
from engine3d.core import m_apply, m_mul, rot_x, rot_y
from missions.m6 import yard_hud as U
from missions.m7 import raid3d as R

from . import bridge as B
from . import chase3d as C
from . import intro3d as I
from . import kill_cine as CINE
from . import kill_gore as GORE
from . import route12 as S
from . import route12_props as P

VX, VY, VZ = S.VASILE_AT
# Same mark as beats.BIRIBEL_POS: no teleport after Old Friends.
BX, BZ, BYAW = 6.2, S.CATWALK_Z, 270.0
# Biribel faces -X at BYAW=270, so +X is behind him and +Z is over his
# left shoulder. The old EYE sat 1.2m back / 0.52m aside: a detached
# full-back view with Biribel looming in the middle distance. This is a
# tight over-the-shoulder: 0.55m back / 0.34m aside, just above shoulder
# height, so he is cropped to the frame edge and Vasile/reticle stay clear.
EYE = (BX + 0.55, VY + 1.74, BZ + 0.34)
# Intro starts a little wider/higher on the same side, then pushes in to
# EYE (previously it pulled backwards, ending even farther behind him).
INTRO_EYE = (BX + 0.97, VY + 1.80, BZ + 0.56)
FOV = 46.0
AIM_YAW, AIM_PITCH, SENS, AIM_YAW_SENS = 4.0, 13.0, 0.085, 0.035
INTRO_S, RAISE_S = 0.70, 0.0
# His line types out at CPS from LINE_AT seconds into the aim, with PAUSE after
# each full stop. It stops on a half-word and waits. The player can fire once
# the price has landed (FIRE_N characters); the shot cuts the line off wherever
# it has got to. If nobody fires, Bodi does, BODI_S after the line stalls.
LINE = ("Son. Maru's team goes in tonight. I'm the one who cuts the cameras. "
        "Kill me, and they walk in blind. I'm still proud of you. "
        "I'm so proud of what you've becom")
LINE_AT, CPS, PAUSE, BODI_S = 0.20, 19.5, 0.22, 3.2
FIRE_N = LINE.index("blind.") + len("blind.")
_T = [0.0]
for _c in LINE:
    _T.append(_T[-1] + 1.0 / CPS + (PAUSE if _c == "." else 0.0))
FADE_S = 0.70
AFTER_S = 0.9                                   # ringing, then the score
HITSTOP_S = 0.045
KNEE_AT, GROUND_AT = CINE.KNEE_AT, CINE.GROUND_AT["chest"]
SHELL_DOWN = (0.95, 2.05, 3.25)                 # seconds into the last shot, one by one
GUARD_S = 0.45                                  # after the choice opens, a click meant for the first shot is not an answer
CAP_HOLD_S, CAP_OUT_S = 1.8, 0.7
LAST_KILL_MODE, LAST_SECOND = "chest", True     # what the films after this find on the deck


def draw_aftermath(r, t_ms, mode=None):
    """Shared corpse + catwalk aftermath renderer for ``m8films._body``."""
    GORE.draw_aftermath(r, t_ms, mode or LAST_KILL_MODE, LAST_SECOND)


_CIG_MESH = None


def _cig_mesh():
    global _CIG_MESH
    if _CIG_MESH is None:
        m = Mesh()
        m.add(box(0.015, 0.015, 0.016, (196, 140, 80), center=(0.0, 0.0, -0.032)))
        m.add(box(0.012, 0.012, 0.056, (236, 232, 222), center=(0.0, 0.0, 0.004)))
        m.add(box(0.014, 0.014, 0.006, (120, 114, 108), center=(0.0, 0.0, 0.035)))
        m.add(box(0.0145, 0.0145, 0.006, (255, 120, 40), center=(0.0, 0.0, 0.041), emissive=True))
        _CIG_MESH = m
    return _CIG_MESH


def _ease(k):
    k = clamp(k, 0.0, 1.0)
    return k * k * (3.0 - 2.0 * k)


def _point(a, b, k):
    return tuple(x + (y - x) * k for x, y in zip(a, b))


def _unit(v):
    length = math.sqrt(sum(x * x for x in v))
    return tuple(x / length for x in v) if length > 1e-9 else (0.0, 0.0, 1.0)


def _yaw_to(dx, dz):
    return math.degrees(math.atan2(dx, dz)) % 360.0


def _wrap(a):
    return (a + 180.0) % 360.0 - 180.0


def _mix(a, b, k):
    keys = set(a) | set(b)
    return {n: a.get(n, 0.0) + (b.get(n, 0.0) - a.get(n, 0.0)) * k for n in keys}


def _full(p):
    """A pose dict with every joint (blend fills NEUTRAL defaults)."""
    return blend(POSES["stand"], p, 1.0)


STAND = (_full({}), 0.0, 90.0, 1.8)             # pose, Z offset, yaw, hit height before the shot


class KillScene:
    _snd = R.RaidScene._snd
    _grab = R.RaidScene._grab
    _project = R.RaidScene._project

    def __init__(self):
        self._active = False
        self.paused = False
        self.done = False
        self.result = None
        self.audio = None
        self._gore = GORE.KillGore()
        self._veil = None
        self._reset()

    def _reset(self):
        self.t = self.real = 0.0
        self.phase = "intro"
        dx, dy, dz = VX - EYE[0], VY + 1.25 - EYE[1], VZ - EYE[2]
        self.base_yaw = _yaw_to(dx, dz)
        self.base_pitch = math.degrees(math.atan2(dy, math.hypot(dx, dz)))
        self.yaw_off = self.pitch_off = 0.0
        self.hits = self.shots = 0
        self.nutshot = self.headshot = False
        self.mode = "chest"
        self.hit_t = self.fire_t = self.slam_t = self._bodi_shot_t = -9.0
        self.kick = self.fade = 0.0
        self.firing = False
        self.aim_t = None
        self.cut = self.cut_real = None
        self.hold = 0.0
        self.second = None                      # the player's answer: True fired again, False lowered the gun
        self._word_t = None
        self._shells_down = 0
        self.death_t = self.closing_t = None
        self.lowered_t = self.end_t = None
        self._witness_from = None
        self.choice = None
        self.lines = []
        self._cue = "unset"
        self._muzzle = self.flash_at = None
        self._flash_basis = None
        self._bodi_flash_basis = None
        self._bodi_muzzle = None
        self._bodi_rounds = 0
        self._finisher_done = False
        self._pump_snd_done = False
        self._shell_ejected = False
        self._knee_snd_done = False
        self._cough_done = False
        self._slam_done = False
        self._walk_steps = 0
        self._last_drip_ev = 0
        self._impact_cam0 = None
        self._reticle_pt = None
        self.stop_until = -9.0
        self.blood = []
        self.cig = None
        self.lb = 1.0
        self._gore.reset()

    # --- lifecycle -------------------------------------------------------------

    def begin(self):
        self._reset()
        self.done = False
        self.result = None
        self._active = True
        self.paused = False
        STATE.m8_kill_active = True
        self.audio = None
        try:
            from .. import m8_audio as _m8_audio
            self.audio = _m8_audio.instance(audio)
            self.audio.warm()
        except Exception:
            self.audio = None
        self._grab(True)
        try:
            hum = _w.hum(("biribel", OUTFIT_GUARD), flags=("shotgun",))
            for mode in ("ready", "aim"):
                R._held(hum, POSES["ready"], "shotgun", mode, ("m7player", mode))
            CINE.warm()
            _w.hum("vasile")
            _w.hum("vasile", flags=("cig_dropped",))
            for w in range(4):
                _w.hum("vasile", hd=True, wound=w, bloody=w > 0,
                       flags=("cig_dropped",) if w else ())
            _w.hum("vasile", hd=True, wound=3, bloody=True, flags=("cig_dropped", "head_wound"))
            _w.hum("vasile", hd=True, wound=3, bloody=True, flags=("cig_dropped", "groin_wound"))
            S.renderer()
        except Exception:
            pass

    def active(self):
        return self._active

    def set_paused(self, paused):
        self.paused = bool(paused)
        self.firing = False
        self._grab(self._active and not self.paused)

    def _release(self, hush=True):
        self._active = self.paused = False
        self.firing = False
        STATE.m8_kill_active = False
        self._grab(False)
        if hush:
            self._stop_score()
        if self.audio is not None:
            try:
                self.audio.stop_loops()
            except Exception:
                pass

    def finish(self, result="done"):
        if self.done:
            return False
        self.done, self.result = True, result
        self._release(hush=False)                # the descent goes on under the same music
        from .. import flow as _flow
        return _flow.on_kill_done(result)

    def _stop_score(self):
        self._cue = None
        try:
            audio.fade_out_music(700)
        except Exception:
            pass

    def _score(self):
        # One long build under the warm line, as long as Bodi's patience. The shot
        # cuts it dead; what he has done starts under the ringing, on his knees, and
        # plays on into the descent. A second shot knocks it down for a moment.
        cue = "rev_trigger" if self.death_t is None else "rev_after" if self.real - self.cut_real > AFTER_S else None
        try:
            if cue is None:
                if self._cue is not None:
                    audio.fade_out_music(40)
            else:
                from .. import m8_audio as _m8_audio
                _m8_audio.music(audio, cue, 0.12 if self._finisher_done and self.t - self.fire_t < 1.0 else 1.0)
        except Exception:
            pass
        self._cue = cue

    def typed(self):
        """How many characters of his line are on screen."""
        if self.cut is not None:
            return self.cut
        if self.aim_t is None:
            return 0
        return min(len(LINE), max(0, bisect.bisect_right(_T, self.t - self.aim_t - LINE_AT) - 1))

    def can_fire(self):
        return self.phase == "aim" and self.death_t is None and self.typed() >= FIRE_N

    def say(self, who, text, dur=3.0):
        try:
            from audio import voice
            ms = voice.play_line(who, text, cut=False)
            if ms:
                dur = max(dur, ms / 1000.0 + 0.3)
        except Exception:
            pass
        self.lines.append((self.real, who, text, dur))
        del self.lines[:-4]

    # --- input / performance clock -------------------------------------------

    def wound_age(self):
        return 0.0 if self.death_t is None else max(0.0, self.t - self.death_t)

    def handle_event(self, event):
        if not self._active or self.paused:
            return
        if event.type == pygame.MOUSEMOTION and self.can_fire():
            dx, dy = event.rel
            self.yaw_off = clamp(self.yaw_off + dx * AIM_YAW_SENS, -AIM_YAW, AIM_YAW)
            self.pitch_off = clamp(self.pitch_off - dy * SENS, -AIM_PITCH, AIM_PITCH)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.can_fire():
            self._fire()
        elif self.phase == "choice" and self.hold >= GUARD_S:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button in (1, 3):
                self._answer(event.button == 1)
            elif event.type == pygame.KEYDOWN and event.key in (pygame.K_e, pygame.K_f):
                self._answer(False)

    def timeline(self):
        """The ``kill_cine`` timeline this death is on."""
        return self.mode + ("_let" if self.second is False else "")

    def _answer(self, again):
        """He fires again, or he does not."""
        global LAST_SECOND
        self.second = LAST_SECOND = bool(again)
        self.phase = "wounded"
        if again:
            self.shots += 1
            self.death_t = self.t - CINE.FINISHER_AT[self.mode]
            self._trigger_finisher()

    def _choose(self, result):
        if self.choice is not None:
            return
        # Capture once. Recoil decay must not keep moving the starting frame.
        self._witness_from = self.aim_dir()
        self.choice = result
        self.lowered_t = self.t
        self.end_t = self.real if result == "shot" else None
        self.firing = False

    def update(self, keys=None):
        if not self._active or self.paused:
            return
        dt = clamp(float(getattr(STATE, "dt", 1.0 / 60.0)), 0.0, 0.05)
        previous_real = self.real
        self.real += dt
        self._snd("update", dt)
        # Only the non-frozen fraction of this frame advances the performance.
        sdt = max(0.0, self.real - max(previous_real, self.stop_until))
        if self.phase == "wounded" and self.death_t is not None:
            sdt *= CINE.time_scale(self.timeline(), self.wound_age())
        self.t += sdt
        if self.phase == "choice":              # only his breathing goes on
            self.death_t += sdt
            self.hold += sdt
            self._snd("heartbeat")
            if self.hold >= CINE.HOLD_S:
                self._answer(False)
        self.kick = max(0.0, self.kick - dt * 5.0)
        self.lb += (1.0 - self.lb) * min(1.0, dt * 1.5)
        if self.phase == "intro" and self.t >= INTRO_S + RAISE_S:
            self.phase, self.aim_t = "aim", self.t
        if self.phase != "intro":
            self._snd("bed", "kill_wind" if self.death_t is None else "kill_after")
        if self.phase == "aim" and self.t - self.aim_t - LINE_AT >= _T[-1] + BODI_S:
            self._fire("bodi")
        # Cigarette tumble physics
        if self.cig is not None and not self.cig["rest"]:
            c = self.cig
            c["vy"] -= 9.8 * sdt
            c["x"] += c["vx"] * sdt
            c["y"] += c["vy"] * sdt
            c["z"] += c["vz"] * sdt
            c["yaw"] = (c["yaw"] + c["vyaw"] * sdt) % 360.0
            c["pitch"] += c["vpitch"] * sdt
            floor_y = VY + 0.012
            if c["y"] <= floor_y:
                c["y"] = floor_y
                if abs(c["vy"]) > 0.45:
                    c["vy"] = -c["vy"] * 0.25
                    c["vx"] *= 0.42
                    c["vz"] *= 0.42
                    c["vpitch"] *= 0.45
                    c["vyaw"] *= 0.55
                else:
                    c["vy"] = 0.0
                    c["vx"] *= max(0.0, 1.0 - 10.0 * sdt)
                    c["vz"] *= max(0.0, 1.0 - 10.0 * sdt)
                    c["vyaw"] *= max(0.0, 1.0 - 10.0 * sdt)
                    c["vpitch"] *= max(0.0, 1.0 - 10.0 * sdt)
                    c["pitch"] += (0.0 - c["pitch"]) * min(1.0, 18.0 * sdt)
                    if abs(c["vx"]) < 0.02 and abs(c["vz"]) < 0.02 and abs(c["pitch"]) < 1.0:
                        c["vx"] = c["vz"] = c["vyaw"] = c["vpitch"] = c["pitch"] = 0.0
                        c["rest"] = True
        if self.phase in ("wounded", "choice"):
            age = self.wound_age()
            tl = self.timeline()
            fin_t = CINE.FINISHER_AT.get(self.mode)
            gnd_t = CINE.GROUND_AT[tl]
            vdx = CINE.vasile_dx(self.mode, age)
            head_w = self._live_head_world()

            # Bodi's 3-round upward OS-12 burst (1:1 real-time sync; self.shots stays 1)
            if self.mode == "bodi":
                for r_idx, t_r in enumerate(CINE.BODI_BURST_AT[1:], start=1):
                    if self._bodi_rounds <= r_idx and age >= t_r:
                        self._bodi_rounds = r_idx + 1
                        self._bodi_shot_t = self.t
                        self.hit_t = self.t
                        self.hits = r_idx + 1
                        if r_idx == 2:
                            self.stop_until = self.real + 0.035
                        b_hit = (VX - 0.03 * r_idx, VY + 1.32 + 0.18 * r_idx, VZ + 0.08 * r_idx)
                        self._snd("bodi_shot", r_idx)
                        self._gore.on_bodi_round(r_idx, b_hit)
                        self._snd("body_hit", self.hits, r_idx == 2, False, 0.5)

            # Knees slamming onto steel grating
            if self.mode in ("chest", "nutshot") and not self._knee_snd_done and age >= KNEE_AT:
                self._knee_snd_done = True
                self._play_single("m8_fall_light", 0.48)

            # Wet blood-cough convulsion spray
            cough_t = CINE.COUGH_AT.get(self.mode)
            if cough_t is not None and not self._cough_done and age >= cough_t:
                self._cough_done = True
                self._gore.on_cough(head_w)
                self._snd("cough_blood")

            # Biribel pump rack, red shell eject, bloody bootsteps, and point-blank finisher
            if fin_t is not None:
                w_shift = 0.47 if self.mode == "nutshot" else 0.0
                if not self._pump_snd_done and age >= CINE.PUMP_START + w_shift + 0.08:
                    self._pump_snd_done = True
                    self._snd("pump")
                if not self._shell_ejected and age >= CINE.PUMP_START + w_shift + 0.15:
                    self._shell_ejected = True
                    self._gore.on_pump_eject((BX - 0.24, VY + 1.24, BZ - 0.12))
                w0 = CINE.WALK_START + w_shift
                if self._walk_steps < 2 and age >= w0 + 0.18 + self._walk_steps * 0.48:
                    self._snd("step", self._walk_steps, True)
                    bx_st = BX - 0.48 * (self._walk_steps + 1)
                    self._gore.add_bootprint(bx_st, BZ - 0.04 + 0.08 * self._walk_steps)
                    self._walk_steps += 1
                if self.second is None and self.phase == "wounded" and age >= CINE.CHOICE_AT[self.mode]:
                    self.phase = "choice"
                if self.second is False and self._word_t is None and age >= CINE.CHOICE_AT[self.mode] + CINE.WORD_AT:
                    self._word_t = self.real
                    self._say_word()

            # Dead-weight slam onto the steel grating
            if not self._slam_done and age >= gnd_t:
                self._slam_done = True
                self.slam_t = self.t
                self._gore.on_body_slam(VX + vdx, VZ - 0.03,
                                        head_blown=(self.headshot or self._finisher_done))
                self._snd("body_slump")

            if self._gore.update(sdt, age, head_pos=head_w, vdx=vdx):
                self._snd("shell_clink")
            if self._gore.drip_events > self._last_drip_ev:
                self._last_drip_ev = self._gore.drip_events
                if age >= gnd_t + 0.2:
                    self._snd("grate_drip", -0.10)

            shot, local = self.cine()
            if shot == "cups":
                for i, at in enumerate(SHELL_DOWN):
                    if self._shells_down <= i and local >= at:
                        self._shells_down = i + 1
                        self._play_single("m8_shell_clink", 0.30)
            if age >= CINE.END_S[tl]:
                self.phase = "closing"
                self.closing_t = self.t
        if self.phase == "closing":
            elapsed = self.t - self.closing_t
            self.fade = clamp(elapsed / FADE_S, 0.0, 1.0)
            if elapsed >= FADE_S:
                self.finish(self.choice)
        if self._active:
            self._score()

    def aim_dir(self):
        y = math.radians(self.base_yaw + self.yaw_off)
        p = math.radians(self.base_pitch + self.pitch_off)
        return (
            math.sin(y) * math.cos(p),
            math.sin(p),
            math.cos(y) * math.cos(p),
        )

    def vasile_spot(self):
        """(x, deck Y, z, yaw, hit height) at the same mark used for drawing."""
        _pose, dz, yaw, h = self._react()
        vdx = CINE.vasile_dx(self.mode, self.wound_age()) if self.death_t is not None else 0.0
        return VX + vdx, VY, VZ + dz, yaw, h

    def aim_offsets_at(self, x, y, z):
        """Offsets that put the reticle on a world point."""
        dx, dy, dz = x - EYE[0], y - EYE[1], z - EYE[2]
        return (_wrap(_yaw_to(dx, dz) - self.base_yaw),
                math.degrees(math.atan2(dy, math.hypot(dx, dz))) - self.base_pitch)

    def _fire(self, by="biribel"):
        """The one round, from Biribel or (if he hesitates) Bodi below: it lands
        on the torso and cuts his line off."""
        global LAST_KILL_MODE, LAST_SECOND
        if self.phase != "aim" or self.death_t is not None:
            return
        self._impact_cam0 = CINE.standoff_camera(self.t, INTRO_S)
        self.cut = self.typed()
        self.cut_real = self.real
        d = self.aim_dir()
        self.nutshot = (
            by == "biribel"
            and _capsule_distance(EYE, d, (VX, VY + 0.92, VZ), (VX, VY + 0.95, VZ), 0.13) is not None
        )
        self.headshot = (
            by == "biribel"
            and not self.nutshot
            and _capsule_distance(EYE, d, (VX, VY + 1.62, VZ), (VX, VY + 1.82, VZ), 0.16) is not None
        )
        if self.nutshot:
            hit = (VX, VY + 0.94, VZ)
        elif self.headshot:
            hit = (VX, VY + 1.76, VZ)
        else:
            hit = (VX, VY + 1.25, VZ)
        if by == "bodi":
            self.mode = "bodi"
        elif self.headshot:
            self.mode = "headshot"
        elif self.nutshot:
            self.mode = "nutshot"
        else:
            self.mode = "chest"
        LAST_KILL_MODE, LAST_SECOND = self.mode, True
        self.shots += 1
        if by == "bodi":
            self._bodi_rounds = 1
            self._bodi_shot_t = self.t
            self._snd("bodi_shot", 0)               # 1:1 synced 3-round upward OS-12 burst
            self.stop_until = self.real             # no mid-burst slowmo stutter on shot 1
        else:
            self.fire_t = self.t
            self.kick = 1.0
            self._snd("kill_blast", self.headshot)
            self.stop_until = self.real + (0.060 if self.headshot else HITSTOP_S)
        self.hits += 1
        self.hit_t = self.t
        self._snd("body_hit", self.hits, self.headshot, False, 0.5)
        if by == "bodi":
            exit_d = (-0.42, 0.52, 0.74)
        else:
            exit_d = d
        self._gore.on_first_shot(self.mode, hit, exit_d)
        try:
            places, _joints, root = _w.hum("vasile").pose_world(
                dict(STAND[0]), (VX, VY, VZ), 90.0, rifle_on=False)
            _, _, head_m, head_org, _, _ = next(pl for pl in places if pl[1] == "head")
            off = m_apply(head_m, (0.0473, 0.0488, 0.1589))
            cx, cy, cz = (off[i] + head_org[i] + root[i] for i in range(3))
        except Exception:
            cx, cy, cz = VX + 0.16, VY + 1.72, VZ - 0.05
        cig_mul = 2.1 if self.headshot else 1.0
        self.cig = dict(x=cx, y=cy, z=cz,
                        vx=0.45 * cig_mul, vy=0.52 * cig_mul, vz=-0.38 * cig_mul,
                        yaw=108.0, pitch=12.0, vyaw=320.0 * cig_mul, vpitch=620.0 * cig_mul, rest=False)
        self.death_t = self.t
        self.phase = "wounded"
        self._choose("shot" if by == "biribel" else "bodi")

    def _say_word(self):
        """What the first shot cut off."""
        from audio import voice  # lazy: scans the takes
        voice.play_line("VASILE", self.last_word(), cut=False)

    def last_word(self):
        return "...become." if self.cut is not None and self.cut > LINE.rindex("I'm so proud") + 12 else "...Proud of you."

    def _play_single(self, name, volume=0.5):
        try:
            if self.audio is not None:
                self.audio._one(name, volume)
            else:
                audio.play(name, volume=volume)
        except Exception:
            pass

    def _live_head_world(self):
        pose, dz, yaw, _h = self._react()
        wound, flags = self._vasile_wound_flags()
        vdx = CINE.vasile_dx(self.mode, self.wound_age()) if self.death_t is not None else 0.0
        return CINE.vasile_head_world(pose, dz, yaw, wound=wound, flags=flags, dx=vdx)

    def _trigger_finisher(self):
        """The second round, point blank, because the player said so."""
        self._finisher_done = True
        self.fire_t = self.t
        self.hit_t = self.t
        self.hits = 2
        self.kick = 1.0
        self.stop_until = self.real + 0.065
        self._snd("kill_blast", True)               # point-blank 12-gauge + cranial shatter + tinnitus
        self._snd("body_hit", 2, True, False, 0.5)
        head_w = self._live_head_world()
        fin_hit = (head_w[0], head_w[1] + 0.10, head_w[2])
        self._gore.on_finisher(fin_hit)

    # --- staging --------------------------------------------------------------

    def _react(self):
        if self.death_t is None:
            return STAND
        return CINE.vasile_performance(self.timeline(), self.wound_age(), self.t)

    def cine(self):
        if self.death_t is None:
            return ("intro", self.t) if self.phase == "intro" else (None, 0.0)
        name, local, _dur = CINE.shot_at(self.timeline(), self.wound_age())
        return name, local

    def camera(self):
        shot, elapsed = self.cine()
        if self.death_t is None:
            # Continuous sideways framing from m8_friends_raise straight into
            # the standoff and trigger pull (zero shoulder jump cuts).
            return CINE.standoff_camera(self.t, INTRO_S)
        head_w = None
        if shot in ("grate", "finisher", "mercy"):
            head_w = self._live_head_world()
        return CINE.camera(
            self.timeline(), self.wound_age(), head_w=head_w, hold=self.hold,
            fire_age=self.t - self.fire_t, slam_age=self.t - self.slam_t,
            impact_cam0=self._impact_cam0,
        )

    def _lights(self):
        try:
            from core.user_settings import SETTINGS
            flash_mul = 0.45 if getattr(SETTINGS, "flash_reduction", False) else 1.0
        except Exception:
            flash_mul = 1.0
        out = []
        f_age = self.t - self.fire_t
        if 0.0 <= f_age < 0.11:
            k = (1.0 - f_age / 0.11) * flash_mul
            lpos = self._muzzle or (BX - 0.8, VY + 1.35, BZ)
            out.append({"pos": lpos, "color": (255, 214, 152),
                        "intensity": (1.0 if self._finisher_done else 2.35) * k, "range": 7.5})
        if self.death_t is not None and self.mode == "bodi":
            b_age = self.t - self._bodi_shot_t
            if 0.0 <= b_age < 0.09:
                k = (1.0 - b_age / 0.09) * flash_mul
                bpos = self._bodi_muzzle or (CINE.BODI_POS[0], 1.55, CINE.BODI_POS[2] + 0.6)
                out.append({"pos": bpos, "color": (255, 200, 128),
                            "intensity": 1.45 * k, "range": 6.0})
        return out

    def draw(self, surface):
        if not self._active:
            return
        tm = int(self.t * 1000.0)
        eye, tgt, fov = self.camera()
        shot, local = self.cine()
        cups = shot == "cups"
        r = B.frame(eye, tgt, fov, tm, k=self._morning(), extra=self._lights(), size=B.play_size(), shells=self._shells_down)
        self._draw_gore(r, tm)
        self._draw_vasile(r, tm)
        self._draw_cig(r, tm)
        if cups:
            self._draw_hand(r, local)
        else:
            self._draw_player(r, tm)
        if self.death_t is not None and self.mode == "bodi":
            self._draw_bodi(r, tm)
        from . import trap3d as T3
        f_age = self.t - self.fire_t
        if self._flash_basis is not None and 0.0 <= f_age * 0.55 < T3.FLASH_S:
            tip, fvec, rx, ry = self._flash_basis
            T3.handheld_flash(r, tm, tip, fvec, rx, ry, f_age * 0.55, 93, "shotgun")
        if self.death_t is not None and self.mode == "bodi" and self._bodi_flash_basis is not None:
            age = self.wound_age()
            tip, fvec, rx, ry = self._bodi_flash_basis
            b_age = self.t - self._bodi_shot_t
            if 0.0 <= b_age < 0.075:
                T3.handheld_flash(r, tm, tip, fvec, rx, ry, b_age * 0.45, 61, "shotgun")
            for r_idx, t_r in enumerate(CINE.BODI_BURST_AT):
                el = age - t_r
                if 0.0 <= el < 0.095:
                    k_tr = el / 0.095
                    dst = (VX - 0.03 * r_idx, VY + 1.18 + 0.18 * r_idx, VZ + 0.08 * r_idx)
                    pa = _point(tip, dst, max(0.0, k_tr - 0.55))
                    pb = _point(tip, dst, min(1.0, k_tr + 0.25))
                    r.add_line3d(pa, pb, (255, 224, 156), 2, layer=2)
        if self.flash_at is not None and self.t - self.flash_at[0] < 0.08:
            r.add_sprite(self.flash_at[1], _fx.glow((255, 220, 170), 0.2, tm, intensity=0.9,
                                                    max_px=16), layer=_fx.FX_LAYER)
        if self.can_fire():
            d = self.aim_dir()
            t_v = (VX - EYE[0]) / d[0] if abs(d[0]) > 1e-4 else 3.18
            aim_pt = (
                VX,
                clamp(EYE[1] + d[1] * t_v, VY + 0.15, VY + 2.02),
                clamp(EYE[2] + d[2] * t_v, VZ - 0.35, VZ + 0.35),
            )
            sx, sy, ok = self._project(r, aim_pt)
            if ok:
                is_nut = _capsule_distance(EYE, d, (VX, VY + 0.92, VZ), (VX, VY + 0.95, VZ), 0.13) is not None
                is_head = (not is_nut) and _capsule_distance(EYE, d, (VX, VY + 1.62, VZ), (VX, VY + 1.82, VZ), 0.16) is not None
                zone = "head" if is_head else ("groin" if is_nut else "chest")
                self._reticle_pt = (int(sx), int(sy), zone)
            else:
                self._reticle_pt = None
        else:
            self._reticle_pt = None
        if cups:
            r.dof_strength, r.dof_focus = 0.7, -math.dist(eye, (B.CUPS[1][0], B.RAIL_Y, B.RAIL_Z))
        S.present(r, surface)
        r.dof_strength = r.dof_focus = 0.0
        self._draw_flash_pulse(surface)
        S.vignette(surface)
        self._letterbox(surface)
        self._hud(surface)

    def _morning(self):
        """The street lamps give up while he is lying there."""
        if self.death_t is None:
            return B.K_KILL
        start = CINE.CUTS[self.timeline()][-1][1]
        return B.K_KILL + (B.K_AFTER - B.K_KILL) * _ease((self.wound_age() - start - 0.4) / 2.2)

    def _draw_hand(self, r, local):
        """Gabi, Seby, Darius: he stands them by the coffee, one at a time."""
        i = next((i for i, at in enumerate(SHELL_DOWN) if local < at + 0.55), None)
        if i is None:
            return
        at = SHELL_DOWN[i]
        up = 1.0 - _ease((local - at + 0.75) / 0.75) if local < at else _ease((local - at - 0.12) / 0.43)
        x = B.SHELLS_X + B.SHELL_GAP * i
        y = B.RAIL_Y + (0.15 * up if local < at else 0.0)
        hand = (x + 0.20 * up, y + 0.050 + (0.13 * up if local >= at else 0.0), B.RAIL_Z + 0.02 * up)
        if local < at:
            hand = (x, y + 0.050, B.RAIL_Z)
            I._put(r, ("shell", i), lambda: P.shell(I.NAMES[i]), (x, y, B.RAIL_Z))
        who = _w.hum(("biribel", OUTFIT_GUARD)).spec
        I._put(r, "pinch", lambda: P.pinch_hand(P.T("char_skin", who["skin"])), hand, (0.0, 0.97, -0.25, 0.0, 0.25, 0.97, 1.0, 0.0, 0.0))
        _w.add(r, P.sleeve((hand[0] + 0.082, hand[1] + 0.120, hand[2] + 0.012), (hand[0] + 0.34, hand[1] + 0.34, hand[2] + 0.14), 0.094,
                           P.T("char_cloth", who["jacket"]), who["shirt"]))

    def _get_veil(self):
        if self._veil is None:
            self._veil = pygame.Surface((WIDTH, HEIGHT))
        return self._veil

    def _draw_flash_pulse(self, surface):
        """Brief restrained flashbulb/arterial screen pulse on point-blank shots."""
        f_age = self.t - self.fire_t
        if not (0.0 <= f_age < 0.085):
            return
        try:
            from core.user_settings import SETTINGS
            if getattr(SETTINGS, "flash_reduction", False):
                return
        except Exception:
            pass
        k = (1.0 - f_age / 0.085) ** 1.6
        veil = self._get_veil()
        veil.fill((176, 46, 36) if (self._finisher_done or self.headshot) else (220, 168, 112))
        veil.set_alpha(int(54 * k))
        surface.blit(veil, (0, 0))

    def _letterbox(self, surface):
        h = int(HEIGHT * 0.115 * R._ease(clamp(self.lb, 0.0, 1.0)))
        if h > 0:
            surface.fill((0, 0, 0), (0, 0, WIDTH, h))
            surface.fill((0, 0, 0), (0, HEIGHT - h, WIDTH, h))

    def _face(self):
        if self.death_t is None:
            return "sad" if self.typed() else "stern"
        return CINE.vasile_face(self.timeline(), self.wound_age())

    def _vasile_wound_flags(self):
        if self.death_t is None:
            return 0, ()
        age = self.wound_age()
        gnd = CINE.GROUND_AT[self.timeline()]
        wound = 1 if age < 0.9 else 2 if age < gnd - 0.35 else 3
        flags = ["cig_dropped"]
        if self.headshot or self._finisher_done:
            flags.append("head_wound")
        elif self.nutshot:
            flags.append("groin_wound")
        return wound, tuple(flags)

    def _draw_vasile(self, r, tm):
        pose, dz, yaw, _height = self._react()
        speaking = (self.death_t is None and 0 < self.typed() < len(LINE)) or (
            self.nutshot and 0.54 <= self.wound_age() <= 1.65
        ) or (self._word_t is not None and 0.0 <= self.real - self._word_t < 0.9)
        mouth = abs(math.sin(self.t * 10.0)) * 0.25 if speaking else 0.0
        wound, flags = self._vasile_wound_flags()
        age = self.wound_age()
        vdx = CINE.vasile_dx(self.mode, age) if self.death_t is not None else 0.0
        head_blown = (self.death_t is not None) and (self.headshot or self._finisher_done)
        GORE.draw_vasile(
            r, pose, (VX + vdx, VY, VZ + dz), yaw, tm,
            mode=self.mode, age=age, hits=self.hits,
            expression=self._face(), mouth=mouth, wound=wound, flags=flags,
            head_blown=head_blown, cough_done=self._cough_done,
            bodi_hits=max(1, self._bodi_rounds),
            amp=0.0 if self.death_t is not None else 0.15,
        )

    def _draw_gore(self, r, tm):
        if self.death_t is None:
            return
        age = self.wound_age()
        self._gore.draw(
            r, tm,
            age=age,
            ground_at=CINE.GROUND_AT[self.timeline()],
            head_blown=(self.headshot or self._finisher_done),
            vdx=CINE.vasile_dx(self.mode, age),
        )

    def _draw_cig(self, r, tm):
        c = self.cig
        if c is None:
            return
        m = Mesh()
        rot = m_mul(rot_y(c["yaw"]), rot_x(c["pitch"]))
        m.add(_cig_mesh(), rot, (c["x"], c["y"], c["z"]))
        _w.add(r, m)
        if r.cam[1] < VY:                       # its ember is on the deck, not under it
            return
        eb = m_apply(rot, (0.0, 0.0, 0.041))
        r.add_sprite((c["x"] + eb[0], c["y"] + eb[1], c["z"] + eb[2]),
                     _fx.glow((255, 118, 38), 0.12, tm, flicker=0.25,
                              core=(255, 220, 150), intensity=0.65, max_px=10),
                     layer=_fx.FX_LAYER)

    def _draw_player(self, r, tm):
        key = ("biribel", OUTFIT_GUARD)
        if self.death_t is None:
            flags = ("shotgun", "nopump")
            hum = _w.hum(key, flags=flags)
            sp_off = -0.72 * self.pitch_off
            base = dict(POSES["ready"], spine=8.0 + sp_off, head_p=-0.55 * self.pitch_off)
            pose = R._shotgun_hold(hum, base, "aim", ("m7player_sg", "aim"), 0.0)
            pos = (BX, VY, BZ)
            yaw = BYAW + _wrap(self.base_yaw + self.yaw_off * 0.40 - BYAW)
            pump_k = 0.0
            draw_pump = True
        else:
            pos, yaw, pose, pump_k, draw_pump = CINE.biribel_state(
                self.timeline(), self.wound_age(), self.base_yaw, self.yaw_off, self.t - self.fire_t,
            )
            flags = ("shotgun", "nopump") if draw_pump else ("shotgun",)
        joints = _w.actor(r, key, pose, pos, yaw, tm, seed=93,
                          amp=0.06 if self.death_t is None else 0.04,
                          rifle_on=True, flags=flags,
                          expression="stern", mouth=0.0, shadow=(2, -0.30))
        if draw_pump and joints:
            R.draw_shotgun_pump(r, joints.get("rhand"), joints.get("rifle_m"), pump_k)
        rm = joints.get("rifle_m") if joints else None
        hand = joints.get("rhand") if joints else None
        if rm is not None and hand is not None:
            from . import trap3d as T3
            off = m_apply(rm, T3.BORE_LOCAL["shotgun"])
            tip = (hand[0] + off[0], hand[1] + off[1], hand[2] + off[2])
            self._muzzle = tip
            self._flash_basis = (
                tip,
                C._f_unit(m_apply(rm, (0.0, 0.0, 1.0))),
                C._f_unit(m_apply(rm, (1.0, 0.0, 0.0))),
                C._f_unit(m_apply(rm, (0.0, 1.0, 0.0))),
            )
        else:
            self._muzzle = joints.get("muzzle") if joints else None
            self._flash_basis = None

    def _draw_bodi(self, r, tm):
        pos, yaw, pose = CINE.bodi_state(self.wound_age())
        joints = _w.actor(r, ("ally", "bodi"), pose, pos, yaw, tm, seed=61,
                          amp=0.05, rifle_on=True, flags=("os12",),
                          expression="stern", mouth=0.0, shadow=(1, -0.5))
        rm = joints.get("rifle_m") if joints else None
        hand = joints.get("rhand") if joints else None
        if rm is not None and hand is not None:
            from . import trap3d as T3
            off = m_apply(rm, T3.BORE_LOCAL["rifle"])
            tip = (hand[0] + off[0], hand[1] + off[1], hand[2] + off[2])
            self._bodi_muzzle = tip
            self._bodi_flash_basis = (
                tip,
                C._f_unit(m_apply(rm, (0.0, 0.0, 1.0))),
                C._f_unit(m_apply(rm, (1.0, 0.0, 0.0))),
                C._f_unit(m_apply(rm, (0.0, 1.0, 0.0))),
            )
        else:
            self._bodi_muzzle = self._bodi_flash_basis = None

    def _text(self, surface, text, y, small=False, alpha=1.0, x=WIDTH // 2):
        font = font_terminal_small if small else font_terminal
        image = font.render(text, True, (222, 216, 202))
        image.set_alpha(int(255 * clamp(alpha, 0.0, 1.0)))
        surface.blit(image, (x - image.get_width() // 2, y - image.get_height() // 2))

    def _hud(self, surface):
        if self.can_fire():
            if self._reticle_pt is not None:
                rx, ry, zone = self._reticle_pt
                col = (218, 86, 78) if zone in ("head", "groin") else (234, 228, 214)
                gap = 4 + int(2 * self.kick)
                arm = 6
                pygame.draw.line(surface, col, (rx - gap - arm, ry), (rx - gap, ry), 1)
                pygame.draw.line(surface, col, (rx + gap, ry), (rx + gap + arm, ry), 1)
                pygame.draw.line(surface, col, (rx, ry - gap - arm), (rx, ry - gap), 1)
                pygame.draw.line(surface, col, (rx, ry + gap), (rx, ry + gap + arm), 1)
                surface.fill(col, (rx, ry, 2, 2))
            else:
                U.reticle(surface, int(2 * self.kick))
            self._text(surface, "Click to fire", HEIGHT - 16, small=True, alpha=0.9)
        if self.phase == "choice":
            a = _ease((self.hold - 0.2) / 0.6)
            self._text(surface, "RIGHT CLICK   Lower it", HEIGHT - 40, alpha=a, x=WIDTH // 2 - 200)
            self._text(surface, "LEFT CLICK   Again", HEIGHT - 40, alpha=a, x=WIDTH // 2 + 200)
        for t0, who, text, duration in self.lines:
            if self.real - t0 < duration:
                self._text(surface, (who + ":  " if who else "") + text, HEIGHT - 105)
        self._caption(surface)
        if self.fade > 0.0:
            veil = self._get_veil()
            veil.fill((0, 0, 0))
            veil.set_alpha(int(255 * self.fade))
            surface.blit(veil, (0, 0))

    def _caption(self, surface):
        """His warm line on the letterbox band; the shot leaves it cut mid-word."""
        n = self.typed()
        if n <= 0:
            return
        if self._word_t is not None:
            el = self.real - self._word_t
            if el < 2.6:
                self._speak(surface, self.last_word(), min(1.0, el / 0.15, (2.6 - el) / 0.7))
            return
        stop = LINE.rfind(". ", 0, max(n - 1, 0))
        start = stop + 2 if stop >= 0 else 0
        text = LINE[start:n] + ("-" if self.cut is not None else "")
        a = 1.0
        if self.cut_real is not None:
            el = self.real - self.cut_real
            if self.nutshot:
                if el >= 2.55:
                    return
                if el < 0.55:
                    a = clamp(1.0 - (el - 0.30) / 0.22, 0.0, 1.0)
                elif el < 0.68:
                    return
                else:
                    text = "Coward."
                    a = min(clamp((el - 0.68) / 0.10, 0.0, 1.0),
                            clamp(1.0 - (el - 2.10) / 0.45, 0.0, 1.0))
            else:
                out = el - CAP_HOLD_S
                if out >= CAP_OUT_S:
                    return
                a = clamp(1.0 - out / CAP_OUT_S, 0.0, 1.0)
        if a <= 0.0:
            return
        self._speak(surface, text, a)

    def _speak(self, surface, text, a):
        """The same speaker tab and caption as the Old Friends film, faded as one layer."""
        from ui import speechbox
        layer = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        speechbox.draw_caption(layer, "VASILE", text)
        layer.set_alpha(int(255 * clamp(a, 0.0, 1.0)))
        surface.blit(layer, (0, 0))


def _capsule_distance(o, d, a, b, rad):
    """First contact distance in world units, or None if the ray misses."""
    if rad < 0.0 or sum(v * v for v in d) <= 1e-18:
        return None
    axis = tuple(b[i] - a[i] for i in range(3))
    height = math.sqrt(sum(v * v for v in axis))
    if height <= 1e-9:
        # The existing helper handles a zero-height capsule as a sphere.
        return _vertical_capsule_distance(o, d, a, 0.0, rad)
    up = tuple(v / height for v in axis)
    reference = (1.0, 0.0, 0.0) if abs(up[0]) < 0.9 else (0.0, 0.0, 1.0)
    side = _unit((up[1] * reference[2] - up[2] * reference[1],
                  up[2] * reference[0] - up[0] * reference[2],
                  up[0] * reference[1] - up[1] * reference[0]))
    forward = (side[1] * up[2] - side[2] * up[1],
               side[2] * up[0] - side[0] * up[2],
               side[0] * up[1] - side[1] * up[0])
    offset = tuple(o[i] - a[i] for i in range(3))
    local_o = tuple(sum(offset[i] * v[i] for i in range(3)) for v in (side, up, forward))
    local_d = tuple(sum(d[i] * v[i] for i in range(3)) for v in (side, up, forward))
    return _vertical_capsule_distance(local_o, local_d, (0.0, 0.0, 0.0), height, rad)


def _vertical_capsule_distance(o, d, base, h, rad):
    length = math.sqrt(sum(v * v for v in d))
    if length <= 1e-9 or rad < 0.0 or h < 0.0:
        return None
    dx, dy, dz = (v / length for v in d)
    ox, oy, oz = (o[i] - base[i] for i in range(3))
    if ox * ox + oz * oz <= rad * rad and 0.0 <= oy <= h:
        return 0.0
    distances = []
    a = dx * dx + dz * dz
    if a > 1e-12:
        b = 2.0 * (ox * dx + oz * dz)
        c = ox * ox + oz * oz - rad * rad
        disc = b * b - 4.0 * a * c
        if disc >= 0.0:
            root = math.sqrt(disc)
            for distance in ((-b - root) / (2.0 * a), (-b + root) / (2.0 * a)):
                if distance >= 0.0 and 0.0 <= oy + distance * dy <= h:
                    distances.append(distance)
    for end in (0.0, h):
        ey = oy - end
        b = ox * dx + ey * dy + oz * dz
        c = ox * ox + ey * ey + oz * oz - rad * rad
        disc = b * b - c
        if c <= 0.0:
            return 0.0
        if disc >= 0.0:
            distance = -b - math.sqrt(disc)
            if distance >= 0.0:
                distances.append(distance)
    return min(distances) if distances else None

_SCENE = None


def scene():
    global _SCENE
    if _SCENE is None:
        _SCENE = KillScene()
    return _SCENE


def begin():
    return scene().begin()


def active():
    return _SCENE is not None and _SCENE.active()


def update(keys=None):
    return scene().update(keys)


def draw(surface):
    return scene().draw(surface)


def handle_event(event):
    return scene().handle_event(event)


def set_paused(paused):
    if _SCENE is not None:
        _SCENE.set_paused(paused)


def abort():
    """Release input and audio without advancing the mission."""
    if _SCENE is not None and _SCENE.active():
        _SCENE.done = True
        _SCENE.result = "aborted"
        _SCENE._release()

def force_finish(reason="fallback"):
    if _SCENE is not None:
        return _SCENE.finish(reason)
    return False