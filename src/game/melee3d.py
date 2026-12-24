"""Gun-butt melee shared by the 3D fights.

``butt_pose`` is the third-person strike for any held gun (story and
multiplayer). ``StoryMelee`` is the [F] strike of the walkable story fights:
M7 raid, M8 mansion and M8 trap mix it into their scenes.
"""
import math

from core.config import audio
from engine3d import POSES, clamp
from engine3d.core import m_apply, m_mul, rot_x, rot_y
from engine3d.hold import POLES, solve_arm_safe

SWING_S = 0.50                      # whole strike
COCK_U, HIT_U, HOLD_U = 0.24, 0.40, 0.54    # beats, as fractions of the swing
HIT_S = HIT_U * SWING_S
GAP_S = 0.65                        # press to press
REACH, CONE = 1.9, 0.55             # metres, min cos to the look direction
STEP_TO, STEP_V = 1.0, 3.2          # the step in stops here (m), at this speed (m/s)
DMG = 45                            # two or three to drop a man from the front
PUSH_M = 0.35
STAGGER_S = 0.9                     # a man who took one does not fire for this long
HEAVY_HP = 200                      # too big for a one-hit takedown

ARMS = ("lsh_p", "lsh_r", "lsh_y", "lel", "rsh_p", "rsh_r", "rsh_y", "rel", "rifle_p", "rifle_y")
PISTOLS = ("pistol", "suppressed_pistol")

# Torso-space keys: right hand on the grip and where the barrel points.  A long
# gun is coiled by the right ribs, then the stock swings through as the muzzle
# goes back over the left shoulder.  A pistol is raised and brought down.
_LONG = (
    dict(spine=-2.0, twist=34.0, head_y=-30.0, head_p=4.0,
         grip=(0.20, 0.26, 0.12), barrel=(-0.40, 0.80, 0.45)),
    dict(spine=16.0, twist=-30.0, head_y=26.0, head_p=2.0,
         grip=(0.06, 0.40, 0.40), barrel=(-0.62, 0.42, -0.42)),
)
_SHORT = (
    dict(spine=-4.0, twist=26.0, head_y=-22.0, head_p=4.0,
         grip=(0.26, 0.58, 0.14), barrel=(-0.10, 0.90, 0.40)),
    dict(spine=20.0, twist=-26.0, head_y=22.0, head_p=4.0,
         grip=(0.02, 0.40, 0.46), barrel=(-0.45, 0.10, 0.88)),
)
_KEYS = {}


def _ease(k):
    k = clamp(k, 0.0, 1.0)
    return k * k * (3.0 - 2.0 * k)


def _wrap(deg):
    return (deg + 180.0) % 360.0 - 180.0


def _solve(hum, key, weapon):
    origin = (0.0, 0.0, 0.0)
    ref = dict(POSES["ready"], **{k: key[k] for k in ("spine", "twist", "head_y", "head_p")})
    sc = getattr(hum, "_scale", 1.0) or 1.0
    torso = m_mul(rot_y(ref["twist"]), rot_x(ref["spine"]))
    root = hum.pose_world(ref, origin, 0.0, rifle_on=False)[2]
    off = m_apply(torso, tuple(c * sc for c in key["grip"]))
    n = math.sqrt(sum(c * c for c in key["barrel"]))
    ad = m_apply(torso, tuple(c / n for c in key["barrel"]))
    ref["rifle_p"] = math.degrees(math.asin(clamp(-ad[1], -1.0, 1.0)))
    ref["rifle_y"] = math.degrees(math.atan2(ad[0], ad[2]))
    ref = solve_arm_safe(hum, ref, origin, 0.0, "r", tuple(root[i] + off[i] for i in range(3)),
                         ((0.8, -1.0, -0.1),) + POLES)
    if weapon in PISTOLS:
        return ref
    joints = hum.pose_world(ref, origin, 0.0, rifle_on=True)[1]
    hand, rm = joints.get("rhand"), joints.get("rifle_m")
    if hand is not None and rm is not None:
        off = m_apply(rm, (0.0, 0.025, 0.245) if weapon == "shotgun" else (0.0, -0.025, 0.26))
        ref = solve_arm_safe(hum, ref, origin, 0.0, "l", tuple(hand[i] + off[i] for i in range(3)),
                             ((0.4, -1.0, 0.0),) + POLES)
    return ref


def _keys(hum, weapon):
    ck = (getattr(hum, "_gl_spec_key", None) or id(hum), weapon)
    got = _KEYS.get(ck)
    if got is None:
        if len(_KEYS) >= 64:
            _KEYS.clear()
        got = _KEYS[ck] = tuple(_solve(hum, k, weapon)
                                for k in (_SHORT if weapon in PISTOLS else _LONG))
    return got


def _mix(a, b, k):
    out = dict(a)
    for name in ARMS + ("spine", "twist", "head_y", "head_p"):
        va = a.get(name, 0.0)
        out[name] = va + _wrap(b.get(name, 0.0) - va) * k
    return out


def butt_pose(hum, pose, u, weapon):
    """``pose`` with the gun-butt strike at ``u`` (0..1) on the upper body."""
    cock, strike = _keys(hum, weapon)
    if u < COCK_U:
        return _mix(pose, cock, _ease(u / COCK_U))
    if u < HIT_U:
        q = (u - COCK_U) / (HIT_U - COCK_U)
        return _mix(_mix(pose, cock, 1.0), strike, q * q)
    if u < HOLD_U:
        return _mix(pose, strike, 1.0)
    return _mix(pose, strike, 1.0 - _ease((u - HOLD_U) / (1.0 - HOLD_U)))


class StoryMelee:
    """[F] for a walkable story fight. The scene supplies px/py/pz, yaw, brain,
    world and the reload fields; ``_melee_other`` is its hook for anyone who is
    not in ``brain.enemies``."""

    def _melee_reset(self):
        self.melee_t = -9.0
        self.melee_due = False
        self.melee_e = None

    def _melee_u(self):
        """0..1 through the strike, or None when there is none."""
        u = (self.t - self.melee_t) / SWING_S
        return u if 0.0 <= u < 1.0 else None

    def _melee_ready(self):
        from cutscenes import revive3d as REV
        return not (self.dying or REV.is_locking(self)
                    or getattr(self, "alex_lifting", False)
                    or getattr(self, "swapping", 0.0) > 0.0
                    or getattr(self, "phase", "") in ("climb", "catwalk"))

    def _melee_target(self):
        """(enemy or None, look direction on the ground)."""
        yr = math.radians(self.yaw)
        fx, fz = math.sin(yr), math.cos(yr)
        best, best_d = None, REACH
        py = getattr(self, "py", 0.0)
        for e in self.brain.enemies:
            if not e["alive"] or not e["live"] or e.get("truck") is not None or abs(e["y"] - py) > 1.0:
                continue
            dx, dz = e["x"] - self.px, e["z"] - self.pz
            d = math.hypot(dx, dz)
            if d < best_d and (d < 0.3 or (dx * fx + dz * fz) / d >= CONE) \
                    and self.world.los((self.px, self.pz), (e["x"], e["z"])):
                best, best_d = e, d
        return best, (fx, fz)

    @staticmethod
    def _melee_behind(e, fx, fz):
        yr = math.radians(e["yaw"])
        return math.sin(yr) * fx + math.cos(yr) * fz > 0.35

    def _melee_prompt(self):
        if not self._melee_ready():
            return None
        e, f = self._melee_target()
        if e is None:
            return None
        return ("Takedown" if self._melee_behind(e, *f) and e["hp"] < HEAVY_HP else "Gun butt"), "F", None

    def _melee_other(self, fx, fz):
        return False

    def _melee(self):
        if self.t - self.melee_t < GAP_S or not self._melee_ready():
            return
        if self.reloading:
            # Shells already seated stay in; the rest of the reload is dropped.
            self.reloading = 0.0
            self._reload_n = 0
            self._reload_dry = False
            self._reload_t_in = ()
            self._pump_done = False
            self._anim_ctl().cancel_reload()
        self.melee_t = self.t
        self.melee_due = True
        self.melee_e = self._melee_target()[0]
        audio.play("melee_swing", volume=0.45)
        if self._fp_active():
            self._fpv_ctl().on_melee(SWING_S, style="butt")

    def _melee_tick(self, dt):
        if not self.melee_due:
            return
        e = self.melee_e
        if e is not None and e["alive"]:
            dx, dz = e["x"] - self.px, e["z"] - self.pz
            d = math.hypot(dx, dz)
            step = min(d - STEP_TO, STEP_V * dt)
            if step > 0.0:
                self.px, self.pz = self.world.move(self.px, self.pz, dx / d * step, dz / d * step)
        if self.t - self.melee_t < HIT_S:
            return
        self.melee_due = False
        e, (fx, fz) = self._melee_target()
        if e is None:
            if self._melee_other(fx, fz):
                self._melee_thud()
            return
        lethal = e["hp"] < HEAVY_HP and self._melee_behind(e, fx, fz)
        dmg = e["hp"] if lethal else DMG
        at = (e["x"] - fx * 0.15, e["y"] + (0.6 if e["kind"] == "dog" else 1.45), e["z"] - fz * 0.15)
        self.brain.hurt_enemy(e, dmg, (self.px, self.pz), hit_ctx=dict(
            is_head=False, hit_zone="chest", hit_pos=at, hit_ray=(fx, -0.05, fz),
            weapon="melee", dmg=dmg, hit_dist=1.0))
        self.impacts.append((self.t, at, "blood"))
        self._melee_thud()
        if e["alive"]:
            e["x"], e["z"] = self.world.move(e["x"], e["z"], fx * PUSH_M, fz * PUSH_M)
            e["tele"] = 0.0
            e["left"] = 0
            e["next_burst"] = max(e["next_burst"], self.t + STAGGER_S)
        elif lethal:
            self.toast = (self.t, "TAKEDOWN")

    def _melee_thud(self):
        self.hit_mark = self.t
        self.cam_kick = min(2.2, self.cam_kick + 1.1)
        audio.play("melee_hit", volume=0.68)
