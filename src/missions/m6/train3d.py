"""Mission 6 - the interactive 3D train scene (``docs/MISSION6_PLOT.md``).

A short shoulder-cam set piece on the rail platform: Biribel covers Volkov's
run to the waiting train, fires the K9 (K93D) over its holo sight, reloads,
and watches the single shot come out of the dark.  Hold RMB to aim down the
sights.  The scene owns its own engine3d Renderer, clock, camera, guards and audio; the top-down mission is frozen
while it runs and hands off to the ending film through ``flow.on_train_done``.

Design rules
    * Deterministic: the clock is a dt accumulator (``STATE.dt``), all
      animation is sin-driven, no wall clock or unseeded RNG.
    * Never strand the mission: ``force_finish`` is idempotent and hands off
      exactly once on success/skip/exception.  A failed run goes to the
      death/failure terminal instead and retries the train checkpoint.
    * Story-safe: Guard return fire is lethal (no 1-HP floor).  Volkov dies at
      25.85 s in every successful run; the player's job is to get him to the
      train, not to save him.  If two or more Guards are still up he is cut
      down in the open and the run fails.
    * Headless: with no input the failure branch runs on its own.
"""
from engine3d import look as _look
from engine3d.hold import _HOLD_KEYS, hold_cached as _hold_cached
import math
import os

import pygame

from core.config import (
    HEIGHT, WIDTH, audio, draw_scanlines, draw_vignette, font_dialogue,
    font_prompt, font_speaker, font_terminal, font_terminal_small,
    get_scaled_mouse, resource_path,
)
from core.state import STATE
from core.outfits import OUTFIT_GUARD
from cutscenes import m6fx3d as _fx
from cutscenes import m6world3d as _w
from cutscenes import fire3d as _fire3d
from . import bloc3d as B
from . import hud3d as _hud
from . import palette3d as P
from engine.assets import load_image
from . import train_combat as _tc
from engine3d import ik as _ik
from engine3d import (
    POSES, Renderer, blend, box, clamp, disc_xz, m_apply, pose_run, rot_x,
    rot_y, tex, v_add,
)
from . import perf as _perf

RES = 0.64                       # internal render scale: 640x448, the PS2 frame
RW, RH = int(WIDTH * RES), int(HEIGHT * RES)
# Every cost in this scene that scales with the buffer area - the readback of
# the colour/depth targets, the sprite composite, the grade LUT, the present
# upscale - is bought back by dropping the internal resolution, so the two
# playable scenes run on a governor (see ``perf.py``).  These two are the
# authored size; a tool that rebinds them (the trailer renders straight at
# picture size) pins the buffer and the governor stands down.
_RW_AUTHORED, _RH_AUTHORED = RW, RH
DITHER_STEP = _fx.DITHER_STEP                  # the grade's ordered dither: 15-bit, 32 levels

CONTROL_AT = 2.0
SHOT_AT = 33.0
CUT_AT = SHOT_AT                  # the dedicated cinematic starts on the shot
HIT_AT = SHOT_AT + 1.45           # Volkov reaches step, glances back -> CRACK
FALL_AT = HIT_AT + 0.30
DOWN_AT = HIT_AT + 1.45
DOORS_AT = SHOT_AT + 9.5          # pneumatic doors hiss shut, cutting warm light
DEPART_AT = SHOT_AT + 10.6        # train rolls away as windows sweep amber
FADE_AT = SHOT_AT + 20.1
# The round lands in slow motion: animation time runs at SLOW_MIN x and eases
# back to real time over SLOW_SPAN seconds, then stays SLOW_LAG behind the
# clock for the rest of the cinematic (the scene is just that much longer).
SLOW_MIN = 0.22
SLOW_SPAN = 0.90
SLOW_LAG = (1.0 - SLOW_MIN) * SLOW_SPAN * 0.5
DURATION = SHOT_AT + 21.5 + SLOW_LAG
PLAYER_HP_FLOOR = 0            # Biribel is not immortal: the train can kill him

# 6-shot cinematic beats, relative to SHOT_AT (~21.5 s total).
CINE_SHOT1_END = 2.8    # Almost Made It -> Shock Impact
CINE_SHOT2_END = 9.5    # The Catch & Vigil (orbiting medium two-shot)
CINE_SHOT3_END = 13.0   # Doors Shut, Warmth Dies
CINE_SHOT4_END = 15.2   # The Turn (bolt click -> Biribel reaction)
CINE_SHOT5_END = 18.0   # Ucilev on the Tower (backlit silhouette + withdraw)
CINE_SHOT6_END = 21.5   # Rise & Handoff to Yard3D
BIRI_RUN_AT = 1.45      # Biribel sprints in right after the shot
BIRI_ARRIVE = 2.75      # ...and reaches Volkov as he drops

# The signal tower.  Ucilev kneels on the cabin roof; the SCOPE shot is taken
# from the cabin window.  The eye MUST stay clear of TOWER_CABIN_BOX (the box
# m6world3d.rail_platform builds for the cabin): every box
# face is painter layer 2, so one that comes within a metre of the lens wins
# the sort against the whole scene and paints the frame flat.  With the eye
# inside the cabin that is exactly what the beat rendered - a featureless
# grey disc with no Volkov, no track, nothing.
TOWER_CABIN_BOX = (16.9, 19.1, 7.0, 8.6, 7.5, 9.5)   # x0 x1 y0 y1 z0 z1
TOWER_KNEE = (18.0, 8.62, 7.70)   # where the rig stands (matches _draw_ucilev)
TOWER_EYE = (17.95, 8.05, 7.16)   # at the window: in front of the cabin (-z)

# Train-only sniper hold. Do not change the shared sniper mesh or kneel pose.
#
# Only the torso is authored here; engine3d.ik.solve_rifle_hold places the
# rifle and both arms every frame: butt in the right shoulder pocket, barrel
# on Volkov's chest, right hand on the grip, left hand on the fore-end.  The
# target is 8.6 m below and 9.5 m out, so the cheek weld needs him to lean
# into the parapet (body_p + spine) with the head tucked down onto the stock;
# these values were searched against ik.rifle_hold_gaps (butt 0, support 0,
# eye 1 cm off the sight line).  The body faces _UCILEV_YAW_OFF to the left
# of the target bearing so the right shoulder blades back.
_UCILEV_KNEEL_AIM = dict(
    POSES["kneel"],
    body_p=15.0,
    spine=50.0,
    spine_r=20.0,
    twist=22.5,
    head_p=50.0,
    head_y=-11.5,
    head_x=0.03,
)
_UCILEV_YAW_OFF = 36.0

# Local lights per frame.  The GL shader holds eight slots (``u_pl_pos[8]``)
# but uploads only ``Renderer.light_cap`` of them, default four; the train opts
# in to all eight in ``_renderer``.  Every rig in ``_light`` stays inside this
# budget so both backends render the same frame.
LIGHT_CAP = 8

# ── background / horizon ─────────────────────────────────────────────────
# Every colour here comes off the 2D game's slate night (``palette3d``): the
# old purple-blue sky and fog were the loudest "stock 3D" tell.
#
# The distance fog (``FOG``) and the night backdrop are the SAME colour at
# the horizon, so far geometry is lerped toward the sky it is supposed to
# stand against.  The old yard albedo (21,24,31) came out of the bake light
# at (11,12,16) - the fog colour exactly - and the background sat on screen
# at 0.3-1.2 luma of contrast: drawn every frame, visible in none of them.
# (tools/m6_bg_contrast.py prints the numbers for both cameras.)
#
# Three knobs, in order of effect:
SKY_HORIZON = P.SLATE         # night() bot: light pollution under the stars
BG_FOG_END = 185.0             # layered skyline mist without black monoliths
YARD_DARK = (18, 22, 30)       # albedo of the NEAREST far-yard mass
YARD_HAZY = (28, 34, 46)       # ...and of the farthest: aerial perspective
                               # lives in the albedo, not in the fog.
FOG = (14, 19, 28)             # cool slate night mist matching the sky toe
SKY_TOP = P.INK                # zenith, and the fill under the sky pass
SKY_GLOW = (56, 38, 26)        # night() sodium: the town's glow on the cloud
                               # (raised for B4; the yard haze disc is gone)

# x, z, w, h, d, window rows, window columns.  Authored inside the yaw the
# player can actually reach - BASE_YAW +- YAW_LIMIT behind a 100 deg
# horizontal lens is yaw -17..153 - because four of the seven old masses sat
# at yaw -21..-42, i.e. behind his left shoulder, and could never be seen.
# The three west masses are kept for the post-shot cinematic, whose impact
# and catch beats look back across the track.
_YARD_MASSES = (
    (-20.0, -31.0, 11.0, 9.0, 7.0, 2, 4),
    (-6.0, -35.0, 9.0, 12.5, 6.0, 3, 3),
    (7.5, -32.0, 13.0, 8.0, 7.0, 2, 5),
    (20.0, -29.5, 9.5, 10.5, 6.0, 3, 3),
    (31.0, -24.0, 10.0, 7.5, 6.0, 2, 4),
    (41.0, -17.0, 8.5, 11.0, 5.5, 3, 3),
    (47.0, -5.0, 7.0, 8.0, 5.0, 2, 3),
    (50.0, 3.0, 9.0, 9.5, 6.0, 2, 3),
    (42.0, 13.0, 8.0, 9.0, 6.0, 2, 3),
    (-33.0, -22.0, 12.0, 7.0, 7.0, 2, 4),
    (-43.0, -28.0, 9.0, 10.0, 6.0, 3, 3),
)
_YARD_STACKS = ((-29.0, -20.0, 15.0), (36.0, -26.0, 13.0), (3.0, -40.0, 17.0))
# A panel-block row behind the masses (x, z, w, h): the town past the yard.
# y is filled at build time; the depth is a constant 10 m.
_YARD_BLOCS = ((-30.0, -96.0, 26.0, 30.0), (-8.0, -100.0, 24.0, 24.0),
               (14.0, -92.0, 22.0, 20.0), (36.0, -98.0, 30.0, 18.0))
# Lamps on the far smokestacks, mast and blocks, filled by the far-yard block
# of ``_draw_platform_dressing`` and read by ``_yard_sprites`` every frame.
_BLOC_BEACONS = []
_RADIO_MAST = (-38.0, -46.0, 34.0)


def _yaw_vis(x, z, limit=None):
    """The platform view cull: is (x, z) inside the player's reachable yaw?"""
    if _FULL_SET:
        return True
    dx = x - PLAYER_POS[0]
    dz = z - PLAYER_POS[2]
    if abs(dx) + abs(dz) < 1e-6:
        return True
    yaw = math.degrees(math.atan2(dx, -dz))
    lim = YAW_LIMIT + 10 if limit is None else limit
    return abs((yaw - BASE_YAW + 180) % 360 - 180) <= lim


def _bloc_beacons():
    """Lamp points of the far-Bloc silhouettes, without building any geometry.

    The set is baked once and only its sprites are re-queued every frame; the
    far yard (and so ``_BLOC_BEACONS``) is not drawn in a frame that reuses the
    cache.  The builders report their lamps at fixed positions, so asking them
    on a throwaway mesh fills the list without adding 190 golden windows - lit
    or not - to the real set.
    """
    from engine3d import Mesh
    sink = Mesh().add
    pts = []
    for cx, cz, ch in _YARD_STACKS:
        if _yaw_vis(cx, cz):
            pts.extend(B.smokestack(sink, cx, cz, ch, base=1.6, top=0.9))
    mx, mz, mh = _RADIO_MAST
    if _yaw_vis(mx, mz):
        pts.extend(B.radio_mast(sink, mx, mz, mh))
    _BLOC_BEACONS.extend(pts)


_YARD_RIDGE_R = 70.0           # radius of the horizon ridge, around the eye
# The yard fight (yard3d) sees the set from every side: it builds the dressing
# with this on - no view cull, the whole ridge ring, back faces kept.
_FULL_SET = False

PLAYER_POS = (-13.0, 0.58, 6.8)
PLAYER_EYE = 1.66
BASE_YAW = 68.0
BASE_PITCH = -3.0
YAW_LIMIT = 35.0
PITCH_LIMIT = 25.0
COVER_LAT_MIN = -1.15             # A/D shift along cam_right (metres)
COVER_LAT_MAX = 1.45
COVER_LAT_SPEED = 3.2
CROUCH_DROP = 0.74                # eye drops behind COVER_TOP_Y=1.54 m
CROUCH_RATE = 7.5

FIRE_INTERVAL = 0.095
RELOAD_TIME = 2.0
RELOAD_TACTICAL = 1.45
RELOAD_EMPTY = 1.90
RELOADTACTICAL = RELOAD_TACTICAL
RELOADEMPTY = RELOAD_EMPTY
RMAG_OUT = 0.22
RMAG_IN = 0.58
RMAGOUT = RMAG_OUT
RMAGIN = RMAG_IN
HIT_DAMAGE = 34
GUARD_HP = 60
TRAIN_DOOR_X = 10.9

# Volkov's 3-act run: (seconds, x, z).  He sprints crate-to-crate along the
# platform, drops off the lip toward the carriage and is hit before the step.
_V_KEYS = (
    (0.0, -9.9, 6.9),
    (2.0, -9.9, 6.9),
    (2.8, -9.3, 6.9),
    (6.4, -4.6, 6.9),
    (7.6, -4.6, 6.9),
    (11.8, 0.9, 6.9),
    (13.4, 0.9, 6.9),
    (17.8, 5.8, 6.9),
    (19.4, 5.8, 6.9),
    (23.4, 9.6, 6.9),
    (24.8, 9.6, 6.9),
    (27.8, 11.4, 6.9),
    (28.5, 11.4, 6.9),
    (30.4, 11.4, 4.5),
    (31.8, 11.4, 3.1),
    (SHOT_AT, 11.2, 1.05),
    (SHOT_AT + 0.85, 11.16, 0.82),   # reaches the step, slows
    (HIT_AT, 11.15, 0.75),           # glances back with a tired nod -> CRACK
    (FALL_AT, 11.05, 0.62),
    (DOWN_AT, 11.0, 0.55),
)

# The platform attack: five archetypes with different silhouettes, weapons,
# fire discipline and movement.  A Guard walks his ``advance`` waypoints once
# the listed time arrives (front lane behind the crates, or the back wall
# lane), so a player who ignores them ends up with the squad on top of the
# train step.  ``reserve`` slots only come in when the player has already
# cleared the platform, so the last run is never six seconds of empty snow.
_GUARD_KINDS = {
    "rifle": dict(hp=60, rifle="rifle", burst=3, gap=0.10, damage=4,
                  speed=0.90, telegraph=0.30, flinch=1.0,
                  idle="cover", move="crouch", label="LINE",
                  lamp=(190, 54, 42)),
    "rusher": dict(hp=46, rifle="os12", burst=4, gap=0.07, damage=3,
                   speed=2.10, telegraph=0.18, flinch=1.2,
                   idle="crouch", move="run", label="BREACHER",
                   lamp=(226, 142, 48)),
    "marksman": dict(hp=54, rifle="sniper", burst=1, gap=0.0, damage=11,
                     speed=0.0, telegraph=0.85, flinch=0.8,
                     idle="kneel", move="kneel", label="MARKSMAN",
                     lamp=(160, 200, 226)),
    "heavy": dict(hp=155, rifle="rifle", burst=2, gap=0.15, damage=9,
                  speed=0.55, telegraph=0.48, flinch=0.45,
                  idle="stand", move="stand", label="HEAVY",
                  lamp=(220, 50, 38)),
    "officer": dict(hp=68, rifle="os12", burst=3, gap=0.09, damage=5,
                    speed=1.00, telegraph=0.28, flinch=1.0,
                    idle="cover", move="run", label="OFFICER",
                    lamp=(224, 190, 96)),
}
# Nobody materialises on the platform.  The near squad comes out of the two
# station doors, the far squad off the back of a truck that crosses the yard
# behind the carriage and parks at the east ramp.  ``spawn`` is still the
# moment a Guard reaches his cover, so the fight keeps its pacing: the
# walk-on (``entry``: source + waypoints, home appended) starts that much
# earlier.  Waypoints are (x, y, z); routes were walked around the crates,
# bench, lamp posts and ticket machine by hand.
_GUARD_SLOTS = (
    # ── Act I: Ambush at the Doors ───────────────────────────────────────
    {"kind": "rifle", "pos": (3.5, 0.58, 3.2), "spawn": 3.4,
     "fire": (5.0, 8.2, 11.8, 16.0),
     "advance": ((7.8, 1.8, 3.3),),
     "entry": ("west", ((4.3, 0.58, 6.8),))},
    {"kind": "marksman", "pos": (9.8, 1.46, 4.1), "spawn": 5.2,
     "fire": (7.6, 13.8, 20.2, 26.8),
     "entry": ("east", ((14.0, 0.58, 7.0), (10.6, 0.58, 4.4)))},
    {"kind": "rusher", "pos": (1.6, 0.58, 3.5), "spawn": 7.0,
     "fire": (8.4, 11.4, 14.8, 18.8),
     "advance": ((8.8, -2.2, 3.4), (11.4, -5.2, 3.5)),
     "entry": ("west", ((4.3, 0.58, 6.8), (3.8, 0.58, 4.0)))},
    {"kind": "officer", "pos": (6.6, 0.58, 7.3), "spawn": 9.2,
     "fire": (10.8, 14.4, 18.2, 22.6),
     "entry": ("east", ((13.8, 0.58, 7.95), (10.0, 0.58, 7.95)))},
    # ── Act II: Troop Truck & Crimson Signal Flare ───────────────────────
    {"kind": "rusher", "pos": (14.5, 0.58, 3.3), "spawn": 15.8,
     "fire": (17.0, 20.0, 23.4, 27.2),
     "advance": ((17.2, 10.6, 3.4), (19.6, 6.8, 3.6), (22.0, 2.4, 3.4)),
     "entry": ("truck", ((22.8, 0.0, 5.6), (21.0, 0.58, 5.9)))},
    {"kind": "heavy", "pos": (17.5, 0.58, 4.2), "spawn": 17.4,
     "fire": (18.8, 22.2, 25.8, 29.6),
     "advance": ((19.2, 13.4, 4.1), (22.8, 9.2, 4.8)),
     "entry": ("truck", ((22.8, 0.0, 5.6), (21.0, 0.58, 5.9)))},
    {"kind": "rifle", "pos": (-2.0, 0.58, 3.1), "spawn": 19.2,
     "fire": (20.6, 24.0, 27.6, 30.8),
     "advance": ((21.4, -5.6, 3.4),),
     "entry": ("west", ((4.3, 0.58, 6.8), (4.2, 0.58, 4.0),
                        (-0.6, 0.58, 3.6)))},
    {"kind": "marksman", "pos": (14.2, 0.58, 6.3), "spawn": 21.0,
     "fire": (22.8, 27.4, 31.2),
     "entry": ("east", ((14.4, 0.58, 7.6),))},
    # ── Act III: Train Horn & Final Boarding Rush ────────────────────────
    {"kind": "heavy", "pos": (16.6, 0.58, 5.2), "spawn": 24.2,
     "fire": (25.6, 28.6, 31.4),
     "advance": ((26.4, 11.8, 4.6),),
     "entry": ("truck", ((22.8, 0.0, 5.6), (21.0, 0.58, 5.9)))},
    {"kind": "officer", "pos": (5.2, 0.58, 3.5), "spawn": 26.8,
     "fire": (28.2, 30.8, 32.3),
     "advance": ((28.6, 1.4, 3.5),),
     "entry": ("west", ((4.3, 0.58, 6.8), (4.6, 0.58, 4.2)))},
    # ── Dynamic Reserves (commit early when a sharp player wipes the lane)
    {"kind": "rusher", "pos": (2.2, 0.58, 3.4), "spawn": 9.8, "reserve": True,
     "fire": (11.2, 14.2, 17.6, 21.2),
     "advance": ((11.6, -2.4, 3.5), (14.0, -6.2, 3.5)),
     "entry": ("west", ((4.3, 0.58, 6.8), (3.6, 0.58, 4.0)))},
    {"kind": "rifle", "pos": (13.6, 0.58, 3.6), "spawn": 17.6, "reserve": True,
     "fire": (18.0, 21.2, 24.6, 28.2),
     "advance": ((19.2, 8.8, 3.6),),
     "entry": ("truck", ((22.8, 0.0, 5.6), (21.0, 0.58, 5.9)))},
    {"kind": "rusher", "pos": (15.4, 0.58, 6.2), "spawn": 21.8, "reserve": True,
     "fire": (23.2, 26.2, 29.4),
     "advance": ((23.8, 10.2, 4.4), (26.2, 6.4, 3.8)),
     "entry": ("truck", ((22.8, 0.0, 5.6), (21.0, 0.58, 5.9)))},
    {"kind": "rifle", "pos": (-1.0, 0.58, 2.8), "spawn": 24.8, "reserve": True,
     "fire": (26.2, 29.2, 31.8),
     "advance": ((27.0, -5.8, 3.4),),
     "entry": ("west", ((4.3, 0.58, 6.8), (4.2, 0.58, 4.0),
                        (0.0, 0.58, 3.5)))},
)
MAX_LIVING = 5

# ── entrances ────────────────────────────────────────────────────────────
DOOR_X = {"west": 4.0, "east": 14.6}    # leaves on the station wall
DOOR_Z = 8.96
DOOR_STEP_Z = 8.72                      # where a Guard first stands, outside
DOOR_OPEN_S = 0.50                      # leaf swing
DOOR_HOLD_S = 1.40                      # open after he steps out
# Seconds a Guard stands at his source before walking: in the doorway while
# the leaf swings, or on the truck bed before he hops down.
_ENTRY_PRE = {"door": 0.55, "truck": 0.45}
# Walk-on speed (m/s): faster than the in-fight advance, they are running to
# their posts, and the heavy still trudges.
_ENTRY_SPEED = {"rifle": 2.8, "rusher": 4.2, "marksman": 2.4,
                "heavy": 2.3, "officer": 3.3}
# The troop truck: crosses the yard behind the carriage, over the level
# crossing past its east end, and stops with the tailgate to the tracks.
TRUCK_X = 24.6
TRUCK_FROM_Z = -34.0                   # z of the truck centre before Act II
TRUCK_STOP_Z = 8.2
TRUCK_START_T = 8.4                    # Act II arrival cue
TRUCK_STOP_T = 12.2                    # parked
TRUCK_GATE_T = (12.30, 12.70)          # tailgate drop
TRUCK_HALF_L = 3.2                     # half length; the cab is at +z
TRUCK_BED_Y = 1.12
TRUCK_READY = TRUCK_GATE_T[1]

# Suppression: two or more living Guards on the platform pin Volkov.  Every
# pinned second costs him up to VOLKOV_DELAY_MAX of his run; if the squad is
# still up when the signal shot comes, the wound is theirs, not Ucilev's.
VOLKOV_PIN_THREAT = 2
VOLKOV_DELAY_MAX = 1.45
VOLKOV_DELAY_RATE = 0.55
RESERVE_CUTOFF = 26.5       # reserves keep pressure alive through Act III
_GUARD_DAMAGE = 6


def _guard_profile(kind):
    return _GUARD_KINDS.get(kind, _GUARD_KINDS["rifle"])


def _make_guard(slot, spec):
    kind = spec.get("kind", "rifle")
    prof = _guard_profile(kind)
    return {
        "slot": slot, "kind": kind,
        "pos": tuple(spec["pos"]), "home": tuple(spec["pos"]),
        "spawn": float(spec["spawn"]), "hp": prof["hp"], "max_hp": prof["hp"],
        "alive": False, "active": False, "dead_t": -9.0, "flinch": 0.0,
        "yaw": 0.0, "spawn_t": -9.0,
        "fire": tuple(spec.get("fire", ())), "next_fire": 0,
        "path": tuple(spec.get("advance", ())), "wp": 0,
        "reserve": bool(spec.get("reserve", False)),
        "burst_left": 0, "burst_next": 0.0, "last_shot_t": -9.0,
        "burst_damage": prof["damage"], "moving": False,
        "entry": _entry_plan(spec, kind),
    }


def _polyline_len(pts):
    return sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def _entry_plan(spec, kind):
    """Walk-on for one slot: source, route (source first, home last), speed,
    the time the walk-on starts and the time he reaches cover.  None for a
    slot without an ``entry`` (old pop-in, still used by bare test dicts)."""
    entry = spec.get("entry")
    if not entry:
        return None
    src, pts = entry
    home = tuple(spec["pos"])
    if src == "truck":
        rear = TRUCK_STOP_Z - TRUCK_HALF_L
        bed = (TRUCK_X, TRUCK_BED_Y, rear + 0.35)
        start = (TRUCK_X, 0.0, rear - 0.55)
        pre = _ENTRY_PRE["truck"]
        ready = TRUCK_READY
    else:
        start = (DOOR_X[src], _SLOT_GROUND, DOOR_STEP_Z)
        bed = start
        pre = _ENTRY_PRE["door"]
        ready = 0.0
    route = (start,) + tuple(tuple(p) for p in pts) + (home,)
    speed = _ENTRY_SPEED.get(kind, 2.8)
    walk = _polyline_len(route) / speed
    t0 = max(ready, float(spec["spawn"]) - pre - walk)
    return {"src": src, "route": route, "bed": bed, "pre": pre,
            "speed": speed, "t0": t0, "arrive": t0 + pre + walk}


def _entry_at(plan, el):
    """(pos, moving, done) ``el`` seconds into a walk-on."""
    route = plan["route"]
    pre = plan["pre"]
    if el < pre:
        if plan["src"] != "truck":
            return route[0], False, False
        # Over the tailgate: a short hop, down and out from the bed.
        k = _smooth(0.0, pre, el)
        b, s = plan["bed"], route[0]
        lift = 0.22 * math.sin(math.pi * k)
        return (b[0] + (s[0] - b[0]) * k,
                b[1] + (s[1] - b[1]) * k * k + lift,
                b[2] + (s[2] - b[2]) * k), False, False
    dist = (el - pre) * plan["speed"]
    for i in range(len(route) - 1):
        a, b = route[i], route[i + 1]
        seg = math.dist(a, b)
        if dist <= seg and seg > 1e-6:
            k = dist / seg
            return tuple(a[j] + (b[j] - a[j]) * k for j in range(3)), True, False
        dist -= seg
    return route[-1], False, True


def _door_open(guards, door, t):
    """0 shut .. 1 open, from the walk-on schedule of every Guard using it."""
    best = 0.0
    for g in guards:
        plan = g.get("entry")
        if not plan or plan["src"] != door or not g.get("active"):
            continue
        t0 = g.get("entry_t0", plan["t0"])
        k = _smooth(t0, t0 + DOOR_OPEN_S, t) * (
            1.0 - _smooth(t0 + plan["pre"] + DOOR_HOLD_S,
                          t0 + plan["pre"] + DOOR_HOLD_S + DOOR_OPEN_S, t))
        best = max(best, k)
    return best


def _truck_z(t):
    """Truck centre z: a hard ease-out from the yard to the ramp."""
    k = _ease((t - TRUCK_START_T) / max(0.1, TRUCK_STOP_T - TRUCK_START_T))
    return TRUCK_FROM_Z + (TRUCK_STOP_Z - TRUCK_FROM_Z) * k

# Crates/cover: (cx, cz, half_w, half_d, top).  Used for drawing and for the
# hitscan blocker test (a shot that hits a crate never reaches a Guard).
_CRATES = (
    (-8.6, 5.9, 0.85, 0.55, 1.52),
    (-3.4, 5.1, 0.75, 0.50, 1.46),
    (1.2, 4.9, 0.80, 0.50, 1.50),
    (6.2, 4.6, 0.80, 0.50, 1.54),
    (9.8, 4.1, 0.55, 0.50, 1.42),
)
_SLOT_GROUND = 0.58
_BALLAST_Y = 0.06          # top of the track bed (m6world3d.rail_platform)
_ROOF_TOP = 2.40


def _ground_at(z):
    """Floor height for an actor at track depth ``z``.

    The platform lip is a real 0.52 m drop at z=2.7; the old ramp returned 0
    on the ballast, which buried every body 6 cm into the track bed.
    """
    return _BALLAST_Y + (_SLOT_GROUND - _BALLAST_Y) * _smooth(1.2, 2.95, z)

# Volkov only, and only his two coffee lines: no callouts and no pin line in
# this run by design.  Vasile is off the net as well - his only M6 dialogue is
# the confession call in the ending film (mission6_ending_shots).
_LINES = (
    (3.0, 6.2, "VOLKOV", "Kim Kim has terrible coffee, I hear."),
    (6.5, 10.2, "VOLKOV", "I'm going to drink all of it."),
)

_cache = {"r": None, "hum": {}, "err": None}
_radio_ui = None


def _radio_widget():
    """Local RadioTransmission so the train scene never pollutes the global log."""
    global _radio_ui
    if _radio_ui is None:
        from ui.radio import RadioTransmission
        _radio_ui = RadioTransmission()
    return _radio_ui


def _anim_t(t):
    """Cinematic animation time for clock ``t``: real time up to the hit, then
    a C1 slow-motion ramp (see SLOW_MIN) that ends SLOW_LAG behind the clock."""
    d = t - HIT_AT
    if d <= 0.0:
        return t
    if d >= SLOW_SPAN:
        return t - SLOW_LAG
    x = d / SLOW_SPAN
    return HIT_AT + SLOW_MIN * d + (1.0 - SLOW_MIN) * SLOW_SPAN * (x ** 3 - 0.5 * x ** 4)


def _smooth(a, b, x):
    x = clamp((x - a) / float(b - a), 0.0, 1.0)
    return x * x * (3 - 2 * x)


def _ease(u):
    u = clamp(u, 0.0, 1.0)
    return 1 - (1 - u) ** 3


_BAYER4 = _fx._BAYER4
_dither_lut = _fx.dither_lut
_ink = _fx.ink
_apply_lut = _fx.apply_lut
_present = _fx.present_crisp
_grade_cine = _fx.grade_cine


def _play_curve(wounded=False):
    """1D (3, 256) uint8 grading curve for GPU PostPipeline."""
    key = "play_curve_w" if wounded else "play_curve"
    curve = _cache.get(key)
    if curve is None:
        import numpy as np
        x = np.arange(256, dtype=np.float32) / 255.0
        x = np.clip((x - 0.024) / 0.976, 0.0, 1.0)
        x = np.clip(0.46 + (x - 0.46) * 1.13, 0.0, 1.0)
        x = x ** 1.08
        sh, mid, hi = (1.0 - x) ** 2, 4.0 * x * (1.0 - x), x ** 2
        chan = [x - 0.008 * sh + 0.018 * mid + 0.020 * hi,
                x + 0.001 * sh + 0.004 * mid + 0.008 * hi,
                x + 0.018 * sh - 0.018 * mid - 0.022 * hi]
        if wounded:
            mean = (chan[0] + chan[1] + chan[2]) / 3.0
            chan = [c * 0.72 + mean * 0.28 for c in chan]
        rows = [np.clip(np.round(v * 255.0), 0, 255).astype(np.uint8) for v in _ink(chan, np)]
        curve = _cache[key] = np.stack(rows, axis=0)
    return curve


def _grade_play(surface, wounded=False):
    """Gameplay grade on the internal buffer: a deeper toe, cool shadows and a
    sodium-warm highlight, as a per-channel LUT like ``_grade_cine`` (never a
    float pass).  Wounded desaturates a little through the same table."""
    try:
        import numpy as np
    except Exception:
        return
    key = "grade_play_lut_w" if wounded else "grade_play_lut"
    lut = _cache.get(key)
    if lut is None:
        x = np.arange(256, dtype=np.float32) / 255.0
        x = np.clip((x - 0.018) / 0.982, 0.0, 1.0)
        x = np.clip(0.45 + (x - 0.45) * 1.07, 0.0, 1.0)
        x = x ** 1.12            # pays back the ink floor: the darks stay deep
        sh, mid, hi = (1.0 - x) ** 2, 4.0 * x * (1.0 - x), x ** 2
        # the 2D split: slate shadows (a little blue, not the old navy), rust
        # mids, amber highs
        chan = [x - 0.004 * sh + 0.016 * mid + 0.014 * hi,
                x + 0.002 * sh + 0.002 * mid + 0.004 * hi,
                x + 0.010 * sh - 0.020 * mid - 0.024 * hi]
        if wounded:
            mean = (chan[0] + chan[1] + chan[2]) / 3.0
            chan = [c * 0.72 + mean * 0.28 for c in chan]
        lut = _cache[key] = _dither_lut(_ink(chan, np), np)
    _apply_lut(surface, lut, np)


def _dist2(a, b):
    return math.hypot(a[0] - b[0], a[2] - b[2])


def _vdist(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


# ── 3D plumbing ──────────────────────────────────────────────────────────
def buffer_size():
    """The internal render buffer ``(w, h)`` for this frame.

    The authored ``RW``/``RH`` are the ceiling; ``perf`` may have locked a
    smaller one for this machine.  A tool that rebinds ``RW``/``RH`` (the
    trailer) pins the size and the governor is not consulted.
    """
    if (RW, RH) != (_RW_AUTHORED, _RH_AUTHORED):
        return RW, RH
    return _perf.buffer_size((WIDTH, HEIGHT))


def _renderer():
    size = buffer_size()
    r = _cache["r"]
    if r is None:
        r = Renderer(size[0], size[1], fog=FOG, fog_start=16.0,
                     fog_end=BG_FOG_END)
        _w.drop_renderer_caches()
    elif (getattr(r, "_tex_w", r.w), getattr(r, "_tex_h", r.h)) != size:
        # A governor tier change: re-target the off-screen frame in place.
        # The projection is resolution independent, so the baked set and the
        # rig templates survive - rebuilding the renderer here used to freeze
        # a frame for ~150 ms right when the machine was already struggling.
        resize = getattr(r, "resize", None)
        if resize is not None:
            resize(size[0], size[1])
        else:
            r = Renderer(size[0], size[1], fog=FOG, fog_start=16.0,
                         fog_end=BG_FOG_END)
            _w.drop_renderer_caches()
    if getattr(r, "backend", "") == "gl":
        r.hdr = True
    cap, glit = _perf.light_cap(LIGHT_CAP), (1.0 if _perf.detail() >= 0.8 else 0.5)
    try:
        from game import perf_governor as _pg  # lazy: governor stays optional
        if _pg.governor().enabled() and not _perf.auto():
            cap = _pg.light_cap(cap)
            # Desktop keeps authored 640x448 intact; mobile enables zero-cost
            # sub-viewport DRS (texture size stays matched to buffer_size(),
            # so _resolution_blend never triggers).
            _pg.apply(r, resize=bool(getattr(r, "_mobile_fast", False)))
    except Exception:
        pass
    if getattr(r, "light_cap", None) != cap:
        r.light_cap = cap
    if getattr(r, "glitter", None) != glit:
        r.glitter = glit
    _cache["r"] = r
    return r


def _sky(r, tm):
    """The night behind both M6 scenes.  The GL pass starts from r.surface:
    repaint the whole sky every frame, or last frame's additive glows pile up
    wherever the sky shows.

    (Not cached: the star field, the moon and the cloud bands are placed from
    the camera's yaw, so a reused frame would lag the parallax during a pan.)
    """
    if getattr(r, "backend", "") != "gl":
        r.surface.fill(SKY_TOP)
    _w.night(r, r.surface, tm, top=SKY_TOP, bot=SKY_HORIZON, stars=140,
             moon=(118.0, 14.0), sodium=(78, 52, 32), seed=71, star_cut=0.58,
             gpu=True)


def _hum(key, wound=0, bloody=False, flags=()):
    """The train's HD rig for ``key`` (optionally a wound stage / bloody gloves).

    Same skeleton as the film rigs, so joints and ground contact agree with
    what is drawn; the detailed geometry is train-only."""
    ck = (key, int(wound), bool(bloody), tuple(flags))
    h = _cache["hum"].get(ck)
    if h is None:
        h = _w.hum(key, True, wound, bloody, flags)
        _cache["hum"][ck] = h
    return h


# Contact shadows for actors standing on the platform slab (painter layer 2):
# the default layer-0 disc is hidden by the slab, so queue it on the slab's own
# layer, nudged behind the actor's feet.
_PLAT_SHADOW = (2, -0.30)


def _shadow_for(z):
    return _PLAT_SHADOW


def _volkov_flags(d):
    """Rig variants over the vigil: the cigarette drops cleanly without loud stickers."""
    if d >= _CIG_D:
        return ("cig_dropped",)
    return ()


def _wound_stage(d):
    """Volkov's chest wound ``d`` seconds after the hit: 0 none, 1-3 spreading."""
    if d < 0.0:
        return 0
    if d < _DEATH_D:
        return 1
    return 2 if d < 3.6 else 3


def _blood_spray(seed, age_ms, ang=math.pi * 0.92, n=38, dur_ms=950):
    """Exit spray: ballistic droplets thrown from the anchor, a few long fast
    streaks and many short ones, fading as they fall.  Screen space like
    ``_fx.sparks`` (depth-scaled), deterministic per seed."""
    parts = []
    for i in range(n):
        h = math.sin(seed * 12.9898 + i * 78.233) * 43758.5453
        u = h - math.floor(h)
        h2 = math.sin(seed * 4.1414 + i * 39.346) * 24634.6345
        v = h2 - math.floor(h2)
        parts.append((ang + (u - 0.5) * 1.15, 1.2 + 4.6 * v * v, 1 + int(v * 2.4)))

    def draw(s, sx, sy, scale, z):
        if age_ms < 0 or age_ms > dur_ms:
            return
        a = age_ms / 1000.0
        fade = 1.0 - age_ms / dur_ms
        for an, sp, w in parts:
            vx, vy = math.cos(an) * sp, math.sin(an) * sp - 0.8
            x = sx + vx * a * scale
            y = sy + (vy * a + 4.9 * a * a) * scale
            tx, ty = x - vx * 0.035 * scale, y - (vy + 9.8 * a) * 0.035 * scale
            col = (int(150 * fade + 40), int(14 * fade), int(18 * fade))
            pygame.draw.line(s, col, (tx, ty), (x, y), w)

    def _gl_lines(sx, sy, scale, z):
        if age_ms < 0 or age_ms > dur_ms:
            return ()
        a = age_ms / 1000.0
        fade = 1.0 - age_ms / dur_ms
        col = (int(150 * fade + 40), int(14 * fade), int(18 * fade))
        out = []
        for an, sp, w in parts:
            vx, vy = math.cos(an) * sp, math.sin(an) * sp - 0.8
            x = sx + vx * a * scale
            y = sy + (vy * a + 4.9 * a * a) * scale
            tx, ty = x - vx * 0.035 * scale, y - (vy + 9.8 * a) * 0.035 * scale
            out.append(((tx, ty), (x, y), col, w))
        return out
    draw._gl_lines = _gl_lines
    return draw


def _drip(i, k):
    """Deterministic 0..1 hash for the spatter layout."""
    h = math.sin(i * 12.9898 + k * 78.233) * 43758.5453
    return h - math.floor(h)


def _trail_points(delay):
    """Where the chest-drag smear lands: the root path while he is lowered."""
    key = ("trail", round(delay, 3))
    pts = _cache.get(key)
    if pts is None:
        pts = []
        d = 0.35
        while d <= _DEATH_D + 1e-6:
            pos, _pose, _yaw, j = _volkov_death_state(HIT_AT + d, delay)
            pts.append((d, j["chest"][0], j["chest"][2]))
            d += 0.12
        _cache[key] = pts
    return pts


# ── world impacts, brass, guard death tracks ─────────────────────────────
_TRAIN_FACE_Z = -2.83      # the carriage side plane the platform fire lands on
_DECAL_CAP = 48
_BRASS_CAP = 40
_BRASS = (200, 160, 72)
_DECAL_COL = {"wood": (22, 15, 10), "snow": (30, 33, 40),
              "metal": (10, 10, 12), "flesh": (70, 8, 12)}


def _world_hit(eye, fwd, tmax=90.0):
    """First world surface along the ray -> (t, kind, normal) or None.

    Crates (wood), the platform top and the ballast bed (snow), and the carriage
    side (metal).  Misses used to spark 40 m out in mid-air; now they land."""
    best = [None]

    def take(t, kind, n):
        if 0.05 < t < tmax and (best[0] is None or t < best[0][0]):
            best[0] = (t, kind, n)

    for cx, cz, hw, hd, top in _CRATES:
        lo = (cx - hw, _SLOT_GROUND, cz - hd)
        hi = (cx + hw, top, cz + hd)
        t = _ray_aabb(eye, fwd, lo, hi)
        if t is None:
            continue
        p = (eye[0] + fwd[0] * t, eye[1] + fwd[1] * t, eye[2] + fwd[2] * t)
        c = ((lo[0] + hi[0]) * 0.5, (lo[1] + hi[1]) * 0.5, (lo[2] + hi[2]) * 0.5)
        h = ((hi[0] - lo[0]) * 0.5, (hi[1] - lo[1]) * 0.5, (hi[2] - lo[2]) * 0.5)
        off = [(p[i] - c[i]) / max(h[i], 1e-6) for i in range(3)]
        ax = max(range(3), key=lambda i: abs(off[i]))
        n = [0.0, 0.0, 0.0]
        n[ax] = 1.0 if off[ax] > 0 else -1.0
        take(t, "wood", tuple(n))
    if fwd[1] < -1e-4:
        t = (_SLOT_GROUND - eye[1]) / fwd[1]
        if eye[2] + fwd[2] * t >= 2.7:
            take(t, "snow", (0.0, 1.0, 0.0))
        else:
            take((_BALLAST_Y - eye[1]) / fwd[1], "snow", (0.0, 1.0, 0.0))
    if fwd[2] < -1e-4:
        t = (_TRAIN_FACE_Z - eye[2]) / fwd[2]
        if 0.05 < eye[1] + fwd[1] * t < 3.4:
            take(t, "metal", (0.0, 0.0, 1.0))
    return best[0]


def _decal_mesh(pos, n, kind, size=0.05):
    """A bullet scar: a thin dark quad 3 mm off the surface it hit."""
    col = _DECAL_COL.get(kind, (14, 14, 16))
    off = 0.004
    if n[1] > 0.5:
        return disc_xz(pos[0], pos[2], size, pos[1] + off, col, n=7,
                       layer=3 if pos[1] > 0.3 else 1)
    if abs(n[2]) >= abs(n[0]):
        return box(size * 1.6, size * 1.6, 0.004, col,
                   center=(pos[0], pos[1], pos[2] + n[2] * off))
    return box(0.004, size * 1.6, size * 1.6, col,
               center=(pos[0] + n[0] * off, pos[1], pos[2]))


def _pack_mesh(r, m):
    """GL rows for a Mesh exactly as ``_w.add`` would queue it (bias 0)."""
    return r.pack(m.verts, [(f[0], f[1], f[2], f[3], None, f[4]) for f in m.faces])


def _add_moved(r, key, build, dx, dy, dz):
    """A cached rigid mesh, translated: GL packs it once and only shifts the
    position columns; the software path shifts a copy of the verts."""
    m = _cache.get(key)
    if m is None:
        m = _cache[key] = build()
    if hasattr(r, "add_packed"):
        rows = _cache.get(key + "_rows")
        if rows is None:
            rows = _cache[key + "_rows"] = _pack_mesh(r, m)
        if rows is not None:
            rows = rows.copy()
            rows[:, 0] += dx
            rows[:, 1] += dy
            rows[:, 2] += dz
            r.add_packed(rows)
        return
    from engine3d import Mesh
    s = Mesh()
    s.verts = [(v[0] + dx, v[1] + dy, v[2] + dz) for v in m.verts]
    s.faces = list(m.faces)
    _w.add(r, s)


def _truck_mesh():
    """Textured Guard troop truck in local space: centre on ground, cab at +z."""
    return _tc.truck_mesh_detailed(TRUCK_HALF_L, TRUCK_BED_Y)


# ── the yard behind the carriage ─────────────────────────────────────────
# Revealed when the carriage pulls out: its own track, a freight siding with
# a parked consist, a signal box and a lamp mast.  All baked into the set.
CARRIAGE_TRACK_Z = -4.4
FREIGHT_Z = -9.8
FREIGHT_END_X = 21.4                   # buffer stop, west of the truck road
_FREIGHT_CARS = (                      # (centre x, kind, body colour)
    (14.4, "box", (58, 34, 28)),
    (1.5, "tank", (30, 32, 36)),
    (-11.4, "gondola", (44, 36, 30)),
    (-24.3, "box", (40, 46, 44)),
)
_FREIGHT_L = 12.0
_SNOW = (176, 186, 202)
SIGNAL_BOX = (17.5, -15.0)
SIGNAL_BOX_SIZE = (4.8, 3.8, 2.85)     # width (x), depth (z), interior+roof height
YARD_MAST = (8.0, -13.2)


def _darker(col, k=0.72):
    return tuple(int(c * k) for c in col)


def _yard_track(add, z, x0, x1):
    """Snow-dusted ballast, ties and rails.  The rails sit at +-0.72, under
    the wagon bodies: at the near track's +-1.5 they ran exactly along the
    carriage's flanks and drew a bright bar across its skirt."""
    add(box(x1 - x0, 0.06, 3.6, tex("ballast", like=(52, 58, 70)),
            center=((x0 + x1) * 0.5, 0.03, z), seg=8))
    sleeper = tex("sleeper", like=(52, 46, 38))
    for x in range(int(x0) + 1, int(x1), 2):
        add(box(0.4, 0.08, 1.9, sleeper, center=(x, 0.10, z)))
    for dz in (-0.72, 0.72):
        add(box(x1 - x0, 0.10, 0.10, (86, 88, 92),
                center=((x0 + x1) * 0.5, 0.16, z + dz), seg=8))


def _freight_car(add, cx, kind, col, z=FREIGHT_Z):
    """One snow-capped wagon, its +z flank toward the platform."""
    L = _FREIGHT_L
    dark = _darker(col)
    body = tex({"box": "boxcar", "tank": "steel"}.get(kind, "rust"), like=col, tint=True)
    face = z + 1.47
    for bx in (cx - L * 0.33, cx + L * 0.33):
        add(box(2.4, 0.55, 2.4, (20, 20, 22), center=(bx, 0.42, z)))
    add(box(L, 0.25, 2.8, (22, 22, 24), center=(cx, 0.85, z), seg=3))
    for side in (-1, 1):
        add(box(0.5, 0.20, 0.30, (30, 30, 32),
                center=(cx + side * (L * 0.5 + 0.2), 0.85, z)))
    if kind == "box":
        add(box(L - 0.3, 2.7, 2.9, body, center=(cx, 2.33, z), seg=4))
        add(box(L - 0.2, 0.18, 3.0, dark, center=(cx, 3.77, z), seg=3))
        add(box(L - 0.6, 0.05, 2.6, _SNOW, center=(cx, 3.89, z), seg=3))
        add(box(2.4, 2.3, 0.06, dark, center=(cx + 0.6, 2.20, face)))
        add(box(2.6, 0.08, 0.08, (24, 24, 26), center=(cx + 0.6, 3.40, face + 0.03)))
        for i in range(-4, 5):
            if abs(i * 1.2 - 0.6) < 1.4:
                continue
            add(box(0.06, 2.6, 0.04, dark, center=(cx + i * 1.2, 2.33, face)))
        add(box(0.9, 0.30, 0.03, (150, 140, 110), center=(cx - 3.2, 2.9, face + 0.02)))
    elif kind == "tank":
        add(box(L - 1.2, 2.2, 2.4, body, center=(cx, 2.25, z), seg=4))
        add(box(L - 1.2, 1.5, 2.8, body, center=(cx, 2.25, z), seg=4))
        add(box(1.0, 0.40, 1.0, dark, center=(cx, 3.55, z)))
        add(box(L - 1.6, 0.05, 1.7, _SNOW, center=(cx, 3.38, z), seg=3))
        add(box(L - 0.4, 0.08, 3.0, (26, 26, 28), center=(cx, 1.10, z), seg=3))
        add(box(2.0, 0.40, 0.03, (170, 150, 70), center=(cx + 2.5, 2.4, z + 1.42)))
    else:
        add(box(L - 0.3, 1.40, 2.9, body, center=(cx, 1.70, z), seg=4))
        add(box(L - 1.0, 0.50, 2.4, (16, 16, 18), center=(cx, 2.55, z), seg=3))
        add(box(L - 1.4, 0.04, 2.0, _SNOW, center=(cx, 2.82, z), seg=3))
        for i in range(-4, 5):
            add(box(0.08, 1.40, 0.04, dark, center=(cx + i * 1.3, 1.70, face)))
    # a drift banked against the flank
    add(box(L - 1.0, 0.12, 0.7, _SNOW, center=(cx, 0.06, z + 1.85), seg=2))


def _yard_set(add):
    """The static yard revealed behind the departing carriage."""
    _yard_track(add, CARRIAGE_TRACK_Z, -40.0, 60.0)
    _yard_track(add, FREIGHT_Z, -38.0, FREIGHT_END_X + 0.6)
    add(box(3.0, 0.14, 4.4, (58, 50, 40), center=(TRUCK_X, 0.10, CARRIAGE_TRACK_Z)))
    for cx, kind, col in _FREIGHT_CARS:
        _freight_car(add, cx, kind, col)
    # buffer stop at the siding's east end
    bx = FREIGHT_END_X
    add(box(0.6, 1.0, 3.0, tex("rust", like=(60, 40, 30), tint=True),
            center=(bx, 0.60, FREIGHT_Z)))
    add(box(0.3, 0.3, 2.4, (44, 30, 24), center=(bx - 0.4, 0.90, FREIGHT_Z)))
    add(box(0.20, 0.20, 0.08, (230, 50, 36), center=(bx, 1.30, FREIGHT_Z + 1.52),
            emissive=True))
    # signal box: real enterable 4.8 m x 3.8 m brick room facing the rail yard
    # with open doorway, paned windows, warm desk lamp, Zarya CRT workstation,
    # telephone desk, filing cabinets, corkboard and medkit.
    sx, sz = SIGNAL_BOX
    bw, bd, bh = SIGNAL_BOX_SIZE
    hw, hd = bw * 0.5, bd * 0.5
    wt = 0.22
    brick = tex("brick", like=(54, 42, 38))
    plaster = tex("concrete", like=(72, 68, 62))
    floor_col = tex("concrete", like=(58, 56, 52))
    trim = (30, 32, 36)
    # floor slab + concrete threshold step at the north doorway
    add(box(bw, 0.08, bd, floor_col, center=(sx, 0.04, sz), seg=2))
    add(box(1.5, 0.07, 0.45, (74, 76, 82), center=(sx + 1.10, 0.035, sz + hd + 0.20)))
    # south, west and east perimeter walls (hollow room)
    add(box(bw, bh, wt, brick, center=(sx, bh * 0.5, sz - hd + wt * 0.5), seg=3))
    add(box(wt, bh, bd, brick, center=(sx - hw + wt * 0.5, bh * 0.5, sz), seg=2))
    add(box(wt, bh, bd, brick, center=(sx + hw - wt * 0.5, bh * 0.5, sz), seg=2))
    # interior plaster wainscot panels so the room reads warm/lit inside
    add(box(bw - wt * 2, bh - 0.16, 0.03, plaster,
            center=(sx, bh * 0.5, sz - hd + wt + 0.02), seg=2))
    add(box(0.03, bh - 0.16, bd - wt * 2, plaster,
            center=(sx - hw + wt + 0.02, bh * 0.5, sz), seg=2))
    add(box(0.03, bh - 0.16, bd - wt * 2, plaster,
            center=(sx + hw - wt - 0.02, bh * 0.5, sz), seg=2))
    # north (+z) facade: paned window (x: sx-1.85..sx+0.15, y: 1.05..2.05) + open doorway (x: sx+0.50..sx+1.70, y: 0..2.18)
    nz = sz + hd - wt * 0.5
    # left corner pier (sx-2.40 .. sx-1.85)
    add(box(0.55, bh, wt, brick, center=(sx - 2.125, bh * 0.5, nz)))
    # below window & above window (sx-1.85 .. sx+0.15)
    add(box(2.00, 1.05, wt, brick, center=(sx - 0.85, 0.525, nz)))
    add(box(2.00, bh - 2.05, wt, brick, center=(sx - 0.85, 2.05 + (bh - 2.05) * 0.5, nz)))
    # middle mullion pier between window and doorway (sx+0.15 .. sx+0.50)
    add(box(0.35, bh, wt, brick, center=(sx + 0.325, bh * 0.5, nz)))
    # lintel above doorway (sx+0.50 .. sx+1.70, y: 2.18..bh)
    add(box(1.20, bh - 2.18, wt, brick, center=(sx + 1.10, 2.18 + (bh - 2.18) * 0.5, nz)))
    # right corner pier (sx+1.70 .. sx+2.40)
    add(box(0.70, bh, wt, brick, center=(sx + 2.05, bh * 0.5, nz)))
    # paned window frame, sill and mullions (open sightline into the lit interior!)
    add(box(2.08, 0.07, wt + 0.08, trim, center=(sx - 0.85, 1.04, nz)))
    add(box(2.08, 0.07, wt + 0.06, trim, center=(sx - 0.85, 2.06, nz)))
    for mx_w in (sx - 1.85, sx - 1.18, sx - 0.52, sx + 0.15):
        add(box(0.06, 1.04, wt + 0.04, trim, center=(mx_w, 1.55, nz)))
    add(box(2.00, 0.05, 0.06, trim, center=(sx - 0.85, 1.55, nz)))
    # doorway frame & ajar wooden door swung inward along the east jamb
    add(box(0.08, 2.18, wt + 0.06, trim, center=(sx + 0.50, 1.09, nz)))
    add(box(0.08, 2.18, wt + 0.06, trim, center=(sx + 1.70, 1.09, nz)))
    add(box(1.28, 0.08, wt + 0.06, trim, center=(sx + 1.10, 2.18, nz)))
    add(box(0.06, 2.06, 0.92, (64, 46, 34), center=(sx + 1.66, 1.07, nz - 0.54)))
    add(box(0.08, 0.04, 0.12, (168, 152, 92), center=(sx + 1.61, 1.02, nz - 0.88)))
    # ceiling, corrugated metal roof, overhang eaves, snow cap, chimney & СИГНАЛ sign
    add(box(bw - wt, 0.10, bd - wt, (44, 44, 46), center=(sx, bh - 0.06, sz), seg=2))
    add(box(bw + 0.45, 0.24, bd + 0.45, tex("metal_rib", like=(30, 32, 38), tint=True),
            center=(sx, bh + 0.12, sz), seg=2))
    add(box(bw + 0.25, 0.06, bd + 0.25, _SNOW, center=(sx, bh + 0.27, sz), seg=2))
    add(box(0.56, 0.10, 0.30, P.SODIUM_PALE, center=(sx + 1.10, 2.38, sz + hd + 0.08),
            emissive=True))
    add(box(3.4, 0.14, 0.26, (28, 30, 34), center=(sx - 0.3, 2.58, sz + hd + 0.10)))
    B.letters(add, "СИГНАЛ", (sx - 0.45, 2.86, sz + hd + 0.18), "+z", px=0.044,
              col=(255, 188, 96), emissive=True)
    add(box(0.32, 0.95, 0.32, (40, 38, 36), center=(sx - 1.5, bh + 0.65, sz - 0.8)))
    # interior operations desk (south-west side, facing +z toward the window/doorway)
    dx0, dz0 = sx - 0.65, sz - 0.95
    add(box(2.70, 0.08, 0.92, tex("crate", like=(78, 60, 44), tint=True),
            center=(dx0, 0.82, dz0), seg=2))
    for lx_d in (dx0 - 1.24, dx0 + 1.24):
        add(box(0.09, 0.78, 0.84, (54, 42, 32), center=(lx_d, 0.43, dz0)))
    add(box(2.44, 0.64, 0.06, (48, 38, 28), center=(dx0, 0.46, dz0 - 0.38)))
    # warm desk lamp on the left side of the desk (visible from outside through window)
    add(box(0.14, 0.03, 0.14, (44, 40, 34), center=(dx0 - 1.05, 0.875, dz0 - 0.15)))
    add(box(0.04, 0.36, 0.04, (54, 48, 40), center=(dx0 - 1.05, 1.06, dz0 - 0.15)))
    add(box(0.24, 0.12, 0.20, P.SODIUM_PALE, center=(dx0 - 0.98, 1.26, dz0 - 0.08),
            emissive=True))
    # real pc_zarya + monitor_crt workstation + telephone desk + medkit inside Signal Box
    try:
        from game import scenery3d as _sc  # lazy
        from engine3d.core import rot_y as _ry
        ws = _sc.workstation("pc_zarya", "monitor_crt", live=False)
        if ws is not None:
            add(ws, _ry(0.0), (dx0 - 0.15, 0.86, dz0 - 0.05))
            scr = _sc.workstation_display("pc_zarya", "monitor_crt", (68, 214, 132))
            if scr is not None:
                add(scr, _ry(0.0), (dx0 - 0.15, 0.86, dz0 - 0.05))
        else:
            add(box(0.50, 0.42, 0.44, (64, 62, 56), center=(dx0 - 0.15, 1.08, dz0 - 0.05)))
            add(box(0.38, 0.28, 0.03, (68, 214, 132), center=(dx0 - 0.15, 1.10, dz0 + 0.18),
                    emissive=True))
        # radio box + baked telephone_base / telephone_handset on the right of the desk
        add(box(0.56, 0.24, 0.36, (40, 44, 40), center=(dx0 + 0.72, 0.98, dz0 - 0.10)))
        add(box(0.34, 0.05, 0.02, (164, 148, 102), center=(dx0 + 0.72, 1.04, dz0 + 0.09),
                emissive=True))
        pbase = _sc.prop("telephone_base", None)
        phand = _sc.prop("telephone_handset", None)
        if pbase is not None:
            add(pbase, _ry(15.0), (dx0 + 0.88, 0.86, dz0 + 0.22))
        if phand is not None:
            add(phand, _ry(15.0), (dx0 + 0.88, 0.99, dz0 + 0.20))
        # side table against the east wall with baked medkit + supplies
        add(box(0.55, 0.76, 0.95, (52, 46, 40), center=(sx + hw - 0.56, 0.42, sz - 0.45)))
        med = _sc.medical_supplies()
        if med is not None:
            add(med, _ry(-90.0), (sx + hw - 0.56, 0.80, sz - 0.45))
    except Exception:
        add(box(0.50, 0.42, 0.44, (64, 62, 56), center=(dx0 - 0.15, 1.08, dz0 - 0.05)))
        add(box(0.38, 0.28, 0.03, (68, 214, 132), center=(dx0 - 0.15, 1.10, dz0 + 0.18),
                emissive=True))
    # filing cabinets along the west interior wall + corkboard on the south wall
    for fz in (sz - 0.95, sz + 0.05):
        add(box(0.56, 1.56, 0.74, (54, 58, 62), center=(sx - hw + 0.56, 0.86, fz)))
        for dr in range(4):
            add(box(0.04, 0.04, 0.22, (118, 122, 126),
                    center=(sx - hw + 0.85, 0.34 + dr * 0.36, fz)))
    add(box(1.45, 0.92, 0.05, (92, 68, 44), center=(sx + 0.55, 1.65, sz - hd + wt + 0.05)))
    for px_c, py_c, col_c in ((-0.40, 0.16, (194, 188, 170)),
                              (0.05, -0.10, (176, 170, 152)),
                              (0.42, 0.12, (206, 198, 180)),
                              (-0.12, 0.20, (186, 84, 72))):
        add(box(0.26, 0.30, 0.02, col_c,
                center=(sx + 0.55 + px_c, 1.65 + py_c, sz - hd + wt + 0.09)))
    # interior chair pushed slightly back from the workstation
    add(box(0.46, 0.07, 0.46, (34, 34, 38), center=(dx0 - 0.10, 0.48, dz0 + 0.82)))
    add(box(0.46, 0.50, 0.07, (34, 34, 38), center=(dx0 - 0.10, 0.76, dz0 + 1.04)))
    add(box(0.07, 0.42, 0.07, (24, 26, 28), center=(dx0 - 0.10, 0.25, dz0 + 0.82)))
    # exterior oil drums beside the west wall (cylindrical barrel meshes)
    _barrel = None
    try:
        from game import scenery3d as _sc
        _barrel = _sc.prop("barrel", None)
    except Exception:
        _barrel = None
    for i, (dx_b, dz_b) in enumerate(((-2.85, 0.95), (-3.55, 0.55), (-3.15, -0.15))):
        if _barrel is not None:
            from engine3d.core import rot_y as _ry
            add(_barrel, tuple(c * 0.86 for c in _ry(i * 53.0)), (sx + dx_b, 0.04, sz + dz_b))
            add(box(0.44, 0.03, 0.44, _SNOW, center=(sx + dx_b, 0.83, sz + dz_b)))
        else:
            add(box(0.58, 0.88, 0.58,
                    tex("crate", like=(66, 40, 28) if i % 2 else (44, 48, 40), tint=True),
                    center=(sx + dx_b, 0.44, sz + dz_b)))
            add(box(0.52, 0.03, 0.52, _SNOW, center=(sx + dx_b, 0.90, sz + dz_b)))
    # lamp mast over the siding
    mx, mz = YARD_MAST
    add(box(0.16, 6.0, 0.16, (34, 38, 44), center=(mx, 3.0, mz)))
    add(box(0.12, 0.10, 0.8, (34, 38, 44), center=(mx, 5.95, mz + 0.4)))
    add(box(0.50, 0.16, 0.36, (P.SODIUM_PALE), center=(mx, 5.86, mz + 0.75),
            emissive=True))
    # sleeper stack and a rail pile on the strip between the two tracks
    for i in range(5):
        add(box(2.2, 0.14, 0.9 - 0.06 * i,
                tex("sleeper", like=(54, 46, 34) if i % 2 else (44, 36, 28)),
                center=(-2.5, 0.07 + 0.14 * i, -7.2)))
    add(box(2.1, 0.04, 0.6, _SNOW, center=(-2.5, 0.72, -7.2)))
    for i, (dz, y) in enumerate(((-0.24, 0.05), (0.0, 0.05), (0.24, 0.05),
                                  (-0.12, 0.15), (0.12, 0.15))):
        add(box(5.0, 0.10, 0.10, (70, 68, 66), center=(6.5 + 0.1 * i, y, -7.1 + dz)))
    add(box(4.6, 0.03, 0.5, _SNOW, center=(6.6, 0.215, -7.1)))


# Two late Guards come out from behind the departing carriage with rifle
# torches and walk the strip between the tracks toward the body: the threat
# is not over, and the pull-back has somewhere to look.  (start, end, set off
# relative to DEPART_AT, walking speed m/s)
# Both start behind the carriage's tail (it clears x 20 about 1.2 s into the
# departure) and stop before the fade.
_TORCH_GUARDS = (
    ((22.4, -7.0), (15.2, -7.1), 4.2, 1.45),
    ((24.2, -7.7), (17.2, -7.6), 4.9, 1.35),
)


def _torch_guard_state(i, t):
    """(pose, pos, yaw, walking, dir) for torch Guard ``i`` at time ``t``."""
    a, b, delay, speed = _TORCH_GUARDS[i]
    key = "torch_route_%d" % i
    route = _cache.get(key)
    if route is None:
        route = _cache[key] = _w.path([a, b])
    stride = _w.walk_stride(route.length, 0.60)
    g0, g1 = _w.walk_span(route.length, stride)
    g = g0 + max(0.0, t - DEPART_AT - delay) * speed
    pose, pos, yaw = _w.walk(_hum(("guard", "rifle")), route, min(g, g1), stride,
                             speed=speed)
    # rifle up at the low ready, torch on the barrel
    for k in ("lsh_p", "lsh_r", "lel", "rsh_p", "rsh_r", "rel", "rifle_p"):
        pose[k] = POSES["ready"][k]
    pose["head_p"] = pose.get("head_p", 0.0) + 6.0
    d = math.hypot(b[0] - a[0], b[1] - a[1])
    return pose, pos, yaw, g < g1, ((b[0] - a[0]) / d, (b[1] - a[1]) / d)


def _yard_set_sprites(r, tm):
    """Lights for ``_yard_set``: queued every frame (geometry is baked)."""
    sx, sz = SIGNAL_BOX
    hd = SIGNAL_BOX_SIZE[1] * 0.5
    # Warm desk lamp + subtle CRT green bounce spilling out the paned window
    r.add_sprite((sx - 0.85, 1.55, sz + hd + 0.05),
                 _fx.window_glow(P.SODIUM, 1.9, 0.95, 0.22),
                 layer=_fx.FX_LAYER)
    r.add_sprite((sx - 0.80, 1.22, sz - 0.85),
                 _fx.crt_bloom(tm, (76, 214, 132), 0.42, 0.32, 0.38),
                 layer=_fx.FX_LAYER)
    r.add_sprite((sx - 1.63, 1.28, sz - 1.03),
                 _fx.glow(P.SODIUM, 0.85, tm, seed=414, core=P.LAMP_WHITE, intensity=0.65),
                 layer=_fx.FX_LAYER)
    r.add_sprite((sx + 1.10, 2.38, sz + hd + 0.14),
                 _fx.sodium_lamp(tm, seed=413, radius_m=1.35, intensity=0.58),
                 layer=_fx.FX_LAYER)
    if r.backend != "gl":                # GL: lamp pools (SET_POOLS)
        r.add_sprite((sx - 0.85, 0.05, sz + hd + 1.1),
                     _fx.window_glow(P.SODIUM, 3.1, 1.9, 0.18),
                     layer=_fx.FX_LAYER)
        r.add_sprite((sx + 1.10, 0.06, sz + hd + 0.8),
                     _fx.window_glow(P.SODIUM, 1.8, 1.2, 0.15),
                     layer=_fx.FX_LAYER)
    r.add_sprite((sx - 1.5, SIGNAL_BOX_SIZE[2] + 1.15, sz - 0.8),
                 _smoke(tm, seed=411, drift=(0.16, -0.30),
                        intensity=0.12, life_ms=3600),
                 layer=_fx.FX_LAYER)
    mx, mz = YARD_MAST
    r.add_sprite((mx, 5.80, mz + 0.75),
                 _fx.sodium_lamp(tm, seed=412, radius_m=3.0, intensity=0.60),
                 layer=_fx.FX_LAYER)
    if r.backend != "gl":                # GL: lamp pools (SET_POOLS)
        r.add_sprite((mx, 3.9, FREIGHT_Z + 1.48),
                     _fx.window_glow((P.SODIUM), 6.0, 2.4, 0.10),
                     layer=_fx.FX_LAYER)
        r.add_sprite((mx, 0.05, mz + 3.0),
                     _fx.window_glow((P.SODIUM), 4.0, 2.6, 0.18),
                     layer=_fx.FX_LAYER)
    r.add_sprite((FREIGHT_END_X, 1.30, FREIGHT_Z + 1.56),
                 _fx.beacon((240, 60, 44), 0.22, tm, phase=0.17,
                            intensity=0.9),
                 layer=_fx.FX_LAYER)


def _smoke(tm, seed, drift, intensity, life_ms):
    """``_fx.cig_smoke`` that skips an anchor far off screen.  A wisp level
    with the camera plane projects at a depth near zero, and the puffs were
    being scaled to a hundred thousand pixels for a frame nobody sees (the
    truck's exhaust cost 600 ms on the vigil pull-back)."""
    d = _fx.cig_smoke(tm, seed=seed, drift=drift, intensity=intensity,
                      life_ms=life_ms)

    def draw(s, sx, sy, scale, z):
        w, h = s.get_size()
        pad = 3.0 * scale
        if scale > 2000.0 or not (-pad < sx < w + pad and -pad < sy < h + pad):
            return
        d(s, sx, sy, scale, z)

    gl_fn = getattr(d, "_gl_surf", None)
    if gl_fn is not None:
        def _gl_surf(sx, sy, scale, z):
            if scale > 2000.0 or scale < 2.0:
                return ()
            pad = 3.0 * scale
            if not (-pad < sx < WIDTH + pad and -pad < sy < HEIGHT + pad):
                return ()
            return gl_fn(sx, sy, scale, z)
        draw._gl_surf = _gl_surf
    return draw


def _swung(mesh, fn):
    mesh.verts = [fn(v) for v in mesh.verts]
    return mesh


def _door_leaf_mesh(k):
    """A Guard door leaf ``k`` open (0..1), hinge at the local origin: it
    swings 105 deg out over the platform."""
    from engine3d import Mesh
    a = math.radians(105.0 * k)
    ca, sa = math.cos(a), math.sin(a)

    def swing(v):
        lx, ly, lz = v
        return (lx * ca + lz * sa, ly, -lx * sa + lz * ca)

    G = _SLOT_GROUND
    m = Mesh()
    m.add(_swung(box(1.02, 1.62, 0.05, (44, 48, 56),
                     center=(0.51, G + 0.81, 0.0)), swing))
    m.add(_swung(box(0.46, 0.50, 0.02, (P.SODIUM_PALE),
                     center=(0.51, G + 1.20, -0.03), emissive=True), swing))
    return m


def _tailgate_mesh(f):
    """The truck tailgate ``f`` dropped (0 up .. 1 hanging), hinge at the
    local origin on the bed edge."""
    b = math.radians(180.0 * f)
    cb, sb = math.cos(b), math.sin(b)

    def gate(v):
        lx, ly, lz = v
        return (lx, ly * cb - lz * sb, -ly * sb + lz * cb)

    return _swung(box(2.2, 0.55, 0.06, (46, 52, 40), center=(0.0, 0.275, 0.0)),
                  gate)


def _add_hinged(r, key, build, k, dx, dy, dz):
    """At rest (k 0 or 1) a hinged part is a cached rigid mesh; only the
    half-second it swings is packed live."""
    if k <= 0.0 or k >= 1.0:
        k = 1 if k >= 1.0 else 0
        _add_moved(r, "%s_%d" % (key, k), lambda: build(k), dx, dy, dz)
        return
    m = build(k)
    m.verts = [(v[0] + dx, v[1] + dy, v[2] + dz) for v in m.verts]
    _w.add(r, m)


def _brass_rows(r, dims):
    """One casing box packed at the origin; per frame it is only translated."""
    rows = _cache.setdefault("brass_rows", {})
    out = rows.get(dims)
    if out is None:
        out = rows[dims] = _pack_mesh(r, box(dims[0], dims[1], dims[2], _BRASS,
                                             center=(0.0, 0.0, 0.0)))
    return out


def _brass_pos(b, t):
    """Ballistic casing with one bounce on the platform -> (pos, airborne)."""
    t0, p0, v, seed = b
    a = max(0.0, t - t0)
    g0 = _SLOT_GROUND + 0.012
    a1 = (v[1] + math.sqrt(max(0.0, v[1] * v[1] + 19.6 * (p0[1] - g0)))) / 9.8
    if a < a1:
        return ((p0[0] + v[0] * a, p0[1] + v[1] * a - 4.9 * a * a,
                 p0[2] + v[2] * a), True)
    vy1 = (9.8 * a1 - v[1]) * 0.30
    a2 = 2.0 * vy1 / 9.8
    bt = a - a1
    y = g0 + (vy1 * bt - 4.9 * bt * bt if bt < a2 else 0.0)
    roll = min(bt, a2 + 0.35) * 0.35
    return ((p0[0] + v[0] * (a1 + roll), y, p0[2] + v[2] * (a1 + roll)),
            bt < a2)


# Guard death tracks: continuous keyed falls on the same footing as the
# Volkov death.  0 crumple, 1 backward fall (headshots), 2 spin-twist fall.
_G_STAGGER = dict(POSES["aim"], spine=-14, head_p=-12, lsh_p=96, lsh_r=26, lel=18,
                  rsh_p=90, rsh_r=40, rel=24, lhip_p=-4, lkn=14, rhip_p=6, rkn=22)
_G_BUCKLE = dict(POSES["slump"], spine=44, head_p=26, lsh_p=40, lsh_r=18, rsh_p=34,
                 rsh_r=16, rifle_p=60)


def _guard_death_pose(track, a):
    """Pose ``a`` seconds after a guard's last hit, for death track ``track``."""
    aim = POSES["aim"]
    if track == 1:
        if a < 0.22:
            return blend(aim, _G_STAGGER, _smooth(0.0, 0.22, a))
        return blend(_G_STAGGER, POSES["dead_back"], _smooth(0.22, 0.85, a))
    if track == 2:
        if a < 0.30:
            return blend(aim, POSES["slump"], _smooth(0.0, 0.30, a) * 0.5)
        return blend(blend(aim, POSES["slump"], 0.5), POSES["dead_side"],
                     _smooth(0.30, 0.95, a))
    if a < 0.38:
        return blend(aim, _G_BUCKLE, _smooth(0.0, 0.38, a))
    return blend(_G_BUCKLE, POSES["dead_front"], _smooth(0.38, 0.95, a))


def _floor_at(x, z):
    """Height a body lands on at (x, z): a crate top, else platform/ballast."""
    for cx, cz, hw, hd, top in _CRATES:
        if abs(x - cx) <= hw and abs(z - cz) <= hd:
            return top + 0.04
    return _ground_at(z)


def _ankles_xz(hum, pose, yaw):
    """Mid-ankle (x, z) relative to the root; skeleton only, no vertex scan."""
    places = hum.placements(pose, rifle_on=False)[0]
    feet = [org for _s, k, _M, org, _g, _fb in places if k == "foot"]
    w = m_apply(rot_y(yaw), (sum(f[0] for f in feet) / len(feet), 0.0,
                             sum(f[2] for f in feet) / len(feet)))
    return (w[0], w[2])


def _guard_landing(hum, track, pos, yaw0):
    """Floor height under the chest once the body has finished falling."""
    fp = _guard_death_pose(track, 1.2)
    fyaw = yaw0 + (75.0 if track == 2 else 0.0)
    ax0, az0 = _ankles_xz(hum, POSES["aim"], yaw0)
    fx, fz = _ankles_xz(hum, fp, fyaw)
    _pl, fj, _r = hum.pose_world(fp, (pos[0] + ax0 - fx, 0.0, pos[2] + az0 - fz),
                                 fyaw, rifle_on=False)
    return _floor_at(fj["chest"][0], fj["chest"][2])


def _guard_body(hum, track, a, pos, yaw0, land=None):
    """(pose, root, yaw, floor) for a guard ``a`` seconds after the kill.

    The rig pitches about the pelvis, so a plain pose blend slides the feet
    back while the body tips: the root is moved to keep the feet where he
    stood.  ``land`` (see _guard_landing) is the floor under the chest at
    rest, so a guard shot off a crate or the platform lip drops instead of
    lying on air.
    """
    pose = _guard_death_pose(track, a)
    yaw = yaw0
    if track == 2:
        yaw = _w.yaw_mix(yaw0, yaw0 + 75.0, _smooth(0.30, 0.95, a))
    ax0, az0 = _ankles_xz(hum, POSES["aim"], yaw0)
    ax, az = _ankles_xz(hum, pose, yaw)
    floor = pos[1]
    if land is not None and abs(land - pos[1]) > 0.05:
        # off the edge once he has tipped past it, accelerating
        k = _smooth(0.30, 0.85, a)
        floor = pos[1] + (land - pos[1]) * k * k
    return pose, (pos[0] + ax0 - ax, floor, pos[2] + az0 - az), yaw, floor


def _spot(pos, target, color, intensity, range_, cone):
    """Aimable local spot: dir points from the lamp toward the target."""
    dx, dy, dz = (target[i] - pos[i] for i in range(3))
    ln = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
    return {"pos": pos, "color": color, "intensity": intensity,
            "range": range_, "kind": "spot",
            "dir": (dx / ln, dy / ln, dz / ln), "cone": cone}


# Lamp pools (GL): where each practical in the set throws its light on the
# baked ground, walls and drifts - (lamp head, pool radius, intensity).  The
# software backend keeps the old additive floor sprites instead.
_POOLS = (
    [((x, 3.50 + _SLOT_GROUND, 6.95), 6.0, 2.4) for x in (-10.0, 0.0, 10.0)]   # street lamps
    + [((x, 3.42, 8.55), 3.8, 1.6) for x in (-15.0, -8.0, 0.0, 8.0, 16.0)]   # canopy lamps
    + [((x, 8.0, 11.3), 10.0, 1.4) for x in (-18.0, -6.0, 6.0, 18.0)]        # floodlights
    + [((dx, 2.37, 8.55), 2.6, 1.2) for dx in DOOR_X.values()]              # door lamps
    + [((YARD_MAST[0], 5.86, YARD_MAST[1] + 0.75), 8.0, 2.0),                # siding mast
       ((SIGNAL_BOX[0] + 1.10, 2.35, SIGNAL_BOX[1] + 2.15), 3.6, 1.15),      # signal box door
       ((SIGNAL_BOX[0] - 0.85, 1.55, SIGNAL_BOX[1] + 2.25), 3.2, 0.90)])     # signal box window spill
_POOL_HOT = (255, 210, 126)     # warm, not cream: the glow sprites no longer
                                # stack on top of the pool centre
SET_POOLS = [{"pos": p, "range": rg, "color": P.SODIUM, "hot": _POOL_HOT,
              "intensity": k * 0.6} for p, rg, k in _POOLS]

_LAMP_POOL_INDEX = {
    "street_0": 0, "street_1": 1, "street_2": 2,
    "canopy_0": 4, "canopy_1": 5, "canopy_2": 6,
}


def _active_set_pools(broken_lamps=()):
    if not broken_lamps:
        return list(SET_POOLS)
    skip = {_LAMP_POOL_INDEX[k] for k in broken_lamps if k in _LAMP_POOL_INDEX}
    return [p for i, p in enumerate(SET_POOLS) if i not in skip]


def _train_offset_at(t):
    if t is None or t <= DEPART_AT:
        return 0.0
    return _ease(clamp((t - DEPART_AT) / 4.6, 0.0, 1.0)) * 72.0


def _light(r, eye=None, fwd=None, t=None, flashes=(), pools=(),
           broken_lamps=(), failed=False):
    """Light rig for the frame (<= LIGHT_CAP local lights)."""
    from engine3d import Light
    final = t is not None and t >= CUT_AT
    # Multiply local lights by surface albedo so warm sodium lamps never wash
    # dark Guard coats into flat tan/orange blocks.
    r.light_albedo = True
    r.light_gain = 2.2 if (final or failed) else 2.35
    if failed:
        # Overrun failure inherits the high-contrast noir winter palette.
        r.light = Light(direction=(-0.32, 0.76, -0.36), ambient=0.16,
                        diffuse=0.58, sky=0.08, tint=(0.84, 0.90, 1.08))
        lights = [
            {"pos": (10.9, 1.85, -2.0), "color": (255, 184, 108),
             "intensity": 1.35, "range": 6.0},
            {"pos": (13.4, 1.4, -1.6), "color": (108, 148, 240),
             "intensity": 1.45, "range": 7.5},
            {"pos": (8.5, 2.6, 2.8), "color": (92, 128, 218),
             "intensity": 0.95, "range": 9.0},
            {"pos": (9.6, 4.2, 7.2), "color": P.SODIUM_PALE,
             "intensity": 0.55, "range": 10.0},
        ]
    elif final:
        c = t - SHOT_AT
        tx = _train_offset_at(t)
        door_open = 1.0 - _smooth(DOORS_AT, DOORS_AT + 0.9, t)
        if c < CINE_SHOT1_END:
            # Shot 1 (front 3/4 from doorway side): warm amber vestibule spill
            # washing across Volkov's face and coat, cold moonlight rim on his
            # back/shoulders, and a crisp muzzle flash pulse on the tower at HIT_AT.
            r.light = Light(direction=(-0.32, 0.76, -0.36), ambient=0.16,
                            diffuse=0.56, sky=0.07, tint=(0.88, 0.92, 1.06))
            lights = [
                _spot((TRAIN_DOOR_X, 2.05, -2.45), (11.15, 1.20, 0.75),
                      (255, 194, 118), 2.15, 7.5, 0.80),
                {"pos": (10.1, 1.75, -1.25), "color": (255, 196, 128),
                 "intensity": 0.65, "range": 5.8},
                {"pos": (13.8, 1.85, 2.60), "color": (108, 148, 246),
                 "intensity": 1.65, "range": 8.0},
                {"pos": (8.6, 1.65, 2.10), "color": (94, 134, 232),
                 "intensity": 1.15, "range": 7.0},
                {"pos": (14.6, 1.65, -2.10), "color": (255, 182, 114),
                 "intensity": 0.50, "range": 5.0},
            ]
            if HIT_AT <= t < HIT_AT + 0.16:
                mf = math.exp(-(t - HIT_AT) / 0.045)
                lights.append({"pos": (TOWER_KNEE[0], TOWER_KNEE[1] + 0.35, TOWER_KNEE[2] - 0.3),
                               "color": (255, 236, 190),
                               "intensity": 3.2 * mf, "range": 10.0})
        elif c < CINE_SHOT2_END:
            # Shot 2: High-contrast noir winter anchored on the warm golden
            # carriage doorway spill + cold indigo moon rims on both figures.
            r.light = Light(direction=(-0.32, 0.76, -0.36), ambient=0.15,
                            diffuse=0.58, sky=0.07, tint=(0.88, 0.92, 1.06))
            key_i = 1.10 + 0.25 * _smooth(CINE_SHOT1_END, CINE_SHOT1_END + 2.0, c)
            lights = [
                _spot((TRAIN_DOOR_X, 1.90, -2.35), (11.45, 0.45, 0.70),
                      (255, 192, 114), 2.35, 7.0, 0.82),
                _spot((10.4, 2.25, -1.65), (11.55, 0.70, 0.65),
                      (255, 204, 144), key_i + 0.20, 7.5, 0.85),
                # Cold indigo moon rims behind/beside the pair
                {"pos": (13.9, 1.35, -1.35), "color": (110, 152, 248),
                 "intensity": 1.95, "range": 6.5},
                {"pos": (8.9, 1.25, -1.45), "color": (98, 138, 236),
                 "intensity": 1.65, "range": 6.0},
                # Soft warm-tinted snow bounce onto Biribel's bowed face + Volkov's cheek
                {"pos": (11.35, 1.10, 2.45), "color": (162, 168, 206),
                 "intensity": 0.48, "range": 4.4},
                {"pos": (14.8, 1.60, -2.20), "color": (255, 180, 112),
                 "intensity": 0.50, "range": 4.5},
            ]
        elif c < CINE_SHOT3_END:
            # Shot 3: Doors hiss shut -> doorway light cuts out, plunging them
            # into cold blue night while departing carriage windows sweep amber.
            r.light = Light(direction=(-0.32, 0.76, -0.36), ambient=0.14,
                            diffuse=0.56, sky=0.06, tint=(0.82, 0.89, 1.10))
            sweep = 0.0
            if t >= DEPART_AT:
                sweep = max(
                    math.exp(-((tx + wx - 11.4) / 1.55) ** 2)
                    for wx in (-12.0, 0.0, 9.0, 15.0, 21.0)
                )
            lights = [
                {"pos": (13.9, 1.40, -1.30), "color": (110, 154, 250),
                 "intensity": 1.85, "range": 7.0},
                {"pos": (9.0, 1.30, -1.40), "color": (98, 142, 240),
                 "intensity": 1.55, "range": 6.5},
                {"pos": (TRAIN_DOOR_X + tx, 1.85, -2.05), "color": (255, 190, 116),
                 "intensity": 1.95 * door_open + 1.45 * sweep, "range": 7.2},
                {"pos": (11.5, 1.45, 2.80), "color": (112, 144, 206),
                 "intensity": 0.36 + 0.55 * sweep, "range": 5.5},
            ]
        elif c < CINE_SHOT4_END:
            # Shot 4: The Turn - crisp noir portrait lighting on Biribel in cold
            # blue night, strong moon rim from the tower side sculpting his glare.
            r.light = Light(direction=(-0.32, 0.76, -0.36), ambient=0.14,
                            diffuse=0.54, sky=0.06, tint=(0.82, 0.89, 1.12))
            lights = [
                {"pos": (14.0, 2.15, 2.20), "color": (136, 178, 255),
                 "intensity": 1.85, "range": 6.5},
                {"pos": (10.2, 1.65, -0.90), "color": (96, 138, 238),
                 "intensity": 1.15, "range": 5.5},
                {"pos": (11.3, 1.42, 2.15), "color": (166, 188, 228),
                 "intensity": 0.68, "range": 4.2},
            ]
        elif c < CINE_SHOT5_END:
            # Shot 5: Ucilev on the Tower - sharp cold moon backlight + rim on
            # rifle & shoulders + warm cabin window underglow + red beacon kiss.
            r.light = Light(direction=(-0.34, 0.76, -0.38), ambient=0.15,
                            diffuse=0.56, sky=0.09, tint=(0.84, 0.90, 1.12))
            lights = [
                {"pos": (20.8, 11.2, 11.2), "color": (148, 186, 255),
                 "intensity": 1.95, "range": 14.0},
                {"pos": (15.4, 10.2, 5.2), "color": (128, 162, 234),
                 "intensity": 0.95, "range": 10.0},
                {"pos": (18.0, 7.65, 6.75), "color": (235, 168, 96),
                 "intensity": 0.90, "range": 5.2},
                {"pos": (19.0, 8.95, 7.75), "color": (255, 64, 46),
                 "intensity": 0.85, "range": 4.2},
            ]
        else:
            # Shot 6: Rise & Handoff to Yard3D - moody indigo night matching
            # Yard3D without blowing out Biribel's K9 into pale white.
            r.light_gain = 1.52
            r.light = Light(direction=(-0.36, 0.74, -0.38), ambient=0.17,
                            diffuse=0.56, sky=0.09, tint=(0.86, 0.91, 1.08))
            lights = [
                {"pos": (14.6, 2.4, 1.8), "color": (110, 146, 228),
                 "intensity": 0.78, "range": 7.5},
                {"pos": (9.2, 2.0, 1.6), "color": (92, 128, 210),
                 "intensity": 0.62, "range": 7.5},
                {"pos": (12.8, 1.8, -5.8), "color": (126, 158, 218),
                 "intensity": 0.80, "range": 11.0},
                {"pos": (YARD_MAST[0], 5.86, YARD_MAST[1] + 0.75),
                 "color": P.SODIUM_PALE, "intensity": 1.05, "range": 16.0},
            ]
    else:
        # Action: deep winter noir base, punchy warm sodium keys, cold moon rim.
        r.light = Light(direction=(-0.42, 0.70, -0.40), ambient=0.23,
                        diffuse=0.76, sky=0.20, tint=(0.82, 0.90, 1.12))
        lights = []
        if "street_1" not in broken_lamps:
            lights.append({"pos": (0.0, 4.2, 7.2), "color": P.SODIUM,
                           "intensity": 1.65, "range": 14.5})
        if "street_2" not in broken_lamps:
            lights.append({"pos": (9.6, 4.2, 7.2), "color": P.SODIUM_PALE,
                           "intensity": 1.55, "range": 14.0})
        lights.extend([
            # Snow-side cold moon rim and carriage window warmth.
            {"pos": (4.0, 6.8, -5.6), "color": P.COLD_RIM,
             "intensity": 0.92, "range": 22.0},
            {"pos": (7.5, 1.6, -3.0), "color": (255, 186, 108),
             "intensity": 0.46, "range": 8.5},
        ])
        if eye is not None and fwd is not None:
            # Weapon fill: the viewmodel sits ~0.8 m from the lens, and with
            # only the scene practicals behind it the receiver went to
            # near-black.  A cool key just over the barrel keeps the metal
            # readable without making it look polished.  The key sits above
            # and slightly left of the aim line (not coaxial): coaxial light
            # hits every face of the gun at the same angle and the viewmodel
            # reads as one flat grey slab.
            rgt = (-fwd[2], 0.0, fwd[0])
            lr = math.sqrt(rgt[0] * rgt[0] + rgt[2] * rgt[2]) or 1.0
            rgt = (rgt[0] / lr, rgt[1] / lr, rgt[2] / lr)
            lights.append({
                "pos": (eye[0] + fwd[0] * 0.34 + rgt[0] * 0.10 + 0.55,
                        eye[1] + 0.72, eye[2] + fwd[2] * 0.34 + rgt[2] * 0.10),
                "color": (204, 212, 226), "intensity": 0.60, "range": 2.2})
    # Transient flashes/explosions/flare win slots ahead of low-priority ambience
    lights = list(flashes) + lights
    r.set_lights(lights[:LIGHT_CAP])
    all_pools = _active_set_pools(broken_lamps) + list(pools)
    if len(all_pools) > 32:
        cam = getattr(r, "cam", None)
        if cam is not None:
            all_pools.sort(key=lambda P: sum((P["pos"][i] - cam[i]) ** 2
                                             for i in range(3)))
        all_pools = all_pools[:32]
    r.set_pools(all_pools)


# ── first-person K9 ──────────────────────────────────────────────────────
# Built in gun space: +z is the muzzle, +y up, +x to the shooter's right,
# origin at the trigger.  Every part is a box - the point is proportions and
# contrast, not polygon count.  Materials are deliberately lifted off true
# black: the scene light multiplies them down, and a real anodised receiver
# (40,44,50) came out as mud.
VM_MUZZLE_Z = 0.84
_VM = {
    "receiver": (90, 96, 108),
    "upper": (76, 82, 94),
    "rail": (44, 48, 56),
    "guard": (60, 64, 70),
    "slot": (24, 26, 30),
    "barrel": (58, 62, 72),
    "steel": (114, 118, 126),
    "optic": (38, 42, 50),
    "lens": (20, 46, 58),
    "mag": (80, 84, 94),
    "grip": (58, 48, 38),
    "stock": (108, 72, 44),
    "glove": (46, 42, 38),
    "sleeve": (30, 30, 34),
    "mark": (156, 158, 154),
    "brass": (148, 122, 64),
    "dot": (255, 78, 64),
}


def _vm_speckle(x, y, z):
    """Anodised receiver: fine grain plus scattered worn chips."""
    n1 = _vm_noise(x, y, z, 700)
    n2 = _vm_noise(x, y, z, 70)
    k = 0.88 + 0.20 * (n2 - 0.5) + 0.18 * (n1 - 0.5)
    if n1 > 0.94:
        k += 0.30
    return k


def _vm_polymer(x, y, z):
    """Moulded handguard: coarser pebble grain, a touch darker at the ends."""
    n1 = _vm_noise(x, y, z, 420)
    n2 = _vm_noise(x, y, z, 55)
    return 0.78 + 0.26 * (n1 - 0.5) + 0.22 * (n2 - 0.5)


def _vm_grain(x, y, z):
    """Stock grain: long bands down the length, broken by plank variation."""
    band = math.sin(y * 170.0 + x * 40.0 + 1.2 * math.sin(z * 35.0))
    plank = _vm_noise(x * 0.2, y, 0.0, 45)
    fine = _vm_noise(x, y, z, 900)
    return 0.80 + 0.28 * band + 0.22 * (plank - 0.5) + 0.14 * (fine - 0.5)


def _vm_stipple(x, y, z):
    """Pebbled grip texture."""
    return 0.52 + 0.90 * _vm_noise(x, y, z, 900)


def _vm_ribs(x, y, z):
    """Vertical magazine ribs."""
    return 0.55 if int(math.floor((x * 3.0 + z) / 0.013)) % 2 else 1.02


def _vm_bluing(z0, z1):
    """Barrel and brake: darker towards the muzzle, as blued steel reads."""
    def tex(x, y, z):
        t = clamp((z - z0) / (z1 - z0), 0.0, 1.0)
        return 1.0 - 0.55 * t + 0.18 * (_vm_noise(x, y, z, 500) - 0.5)
    return tex


def _vm_noise(x, y, z, s):
    """Deterministic 0..1 hash of a point quantised to 1/s metres."""
    h = (round(x * s) * 374761393 + round(y * s) * 668265263
         + round(z * s) * 2147483647) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFF) / 65535.0


def _vm_part(m, w, h, d, col, center, rx=0.0, em=False, seg=None, tex=None,
             skip=(), cols=None):
    """One box in gun space, optionally pitched about the trigger.

    ``tex(x, y, z)`` returns a brightness multiplier for each face, sampled at
    the face centre in gun space; ``seg`` subdivides the box so the pattern
    has cells to vary across.  ``cols`` overrides sides (top/bottom/...).
    The GL path has no UVs, so texture is per-face colour.
    """
    part = box(w, h, d, col, center=(0.0, 0.0, 0.0), cols=cols, emissive=em,
               seg=seg, skip=skip)
    if tex is not None:
        faces = []
        for idx, c, layer, ds, e in part.faces:
            n = len(idx)
            x = sum(part.verts[i][0] for i in idx) / n
            y = sum(part.verts[i][1] for i in idx) / n
            z = sum(part.verts[i][2] for i in idx) / n
            k = tex(x, y, z)
            faces.append((idx, tuple(min(255, int(v * k)) for v in c),
                          layer, ds, e))
        part.faces = faces
    if rx:
        m.add(part, rot_x(rx), center)
    else:
        m.add(part, t=center)


def _vm_tapered_limb(m, p0, p1, rx0, ry0, rx1, ry1, col, sides=6, cap0=True, cap1=True):
    """Add a tapered polygonal limb/forearm tube from ``p0`` to ``p1`` in gun space."""
    from engine3d.core import Mesh
    dx, dy, dz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
    ln = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
    fwd = (dx / ln, dy / ln, dz / ln)
    ref = (0.0, 1.0, 0.0) if abs(fwd[1]) < 0.92 else (1.0, 0.0, 0.0)
    # right = ref x fwd, up = fwd x right
    rgt = (ref[1] * fwd[2] - ref[2] * fwd[1],
           ref[2] * fwd[0] - ref[0] * fwd[2],
           ref[0] * fwd[1] - ref[1] * fwd[0])
    rl = math.sqrt(rgt[0] ** 2 + rgt[1] ** 2 + rgt[2] ** 2) or 1.0
    rgt = (rgt[0] / rl, rgt[1] / rl, rgt[2] / rl)
    up = (fwd[1] * rgt[2] - fwd[2] * rgt[1],
          fwd[2] * rgt[0] - fwd[0] * rgt[2],
          fwd[0] * rgt[1] - fwd[1] * rgt[0])

    ring0, ring1 = [], []
    for i in range(sides):
        ang = (i + 0.5) * (2.0 * math.pi / sides)
        ca, sa = math.cos(ang), math.sin(ang)
        ring0.append(tuple(p0[k] + rgt[k] * (ca * rx0) + up[k] * (sa * ry0) for k in range(3)))
        ring1.append(tuple(p1[k] + rgt[k] * (ca * rx1) + up[k] * (sa * ry1) for k in range(3)))

    part = Mesh()
    for i in range(sides):
        j = (i + 1) % sides
        # subtle top/bottom shading variation per facet
        s = 0.88 + 0.22 * (0.5 + 0.5 * math.sin((i + 1.0) * (2.0 * math.pi / sides)))
        fc = tuple(min(255, max(0, int(c * s))) for c in col)
        part.face([ring0[i], ring0[j], ring1[j], ring1[i]], fc, layer=2, double=True)
    if cap0:
        part.face(list(reversed(ring0)), col, layer=2, double=True)
    if cap1:
        part.face(list(ring1), col, layer=2, double=True)
    m.add(part)


def _vm_box_rot(m, w, h, d, col, center, rx=0.0, ry=0.0, rz=0.0, cols=None):
    """Add an oriented box in gun space (Euler rz -> rx -> ry)."""
    from engine3d.core import m_mul, rot_y, rot_z
    part = box(w, h, d, col, center=(0.0, 0.0, 0.0), cols=cols)
    mat = m_mul(rot_y(ry), m_mul(rot_x(rx), rot_z(rz)))
    m.add(part, mat, center)


_LHAND_HOME = (-0.022, -0.016, 0.238)


def _vm_asset_lhand():
    """Articulated left support glove + Guard coat forearm (separate sub-mesh for reload)."""
    from engine3d.core import Mesh
    m = Mesh()
    B = _vm_box_rot
    T = _vm_tapered_limb
    # Biribel's M6 Guard kit: matte black leather gloves + charcoal knuckle
    # armor + Guard black wool coat sleeve + decree red cuff stripe.
    leather = (24, 26, 30)
    leather_hi = (36, 40, 46)
    knuckle = (44, 48, 56)
    strap = (54, 58, 66)
    coat = (26, 28, 32)
    cuff = (34, 37, 43)
    armband = (156, 34, 36)
    glove_cols = {"top": leather_hi, "bottom": (16, 18, 21)}

    # ── LEFT SUPPORT HAND (C-clamp / stubby foregrip at z ~0.21..0.27) ──
    # Contoured palm hugged tight against the left side of the stubby foregrip
    B(m, 0.022, 0.052, 0.056, leather, (-0.022, -0.016, 0.238),
      rx=8.0, ry=-6.0, rz=10.0, cols=glove_cols)
    # Padded knuckle guard along the outer-front knuckles
    B(m, 0.012, 0.050, 0.018, knuckle, (-0.025, -0.014, 0.266),
      rx=8.0, ry=-12.0, rz=10.0)
    # Four articulated fingers wrapping around the front & right of the stubby grip
    for i in range(4):
        fy = 0.008 - i * 0.0155
        # Front phalanx across the foregrip front face
        B(m, 0.036, 0.0125, 0.015, leather, (-0.002, fy, 0.273),
          rx=4.0, ry=6.0, cols=glove_cols)
        # Curled fingertip gripping the right side of the stubby grip
        B(m, 0.013, 0.0120, 0.022, leather, (0.018, fy - 0.001, 0.258),
          ry=-8.0, cols=glove_cols)
    # High thumb resting cleanly along the left side of the handguard
    B(m, 0.014, 0.016, 0.034, leather, (-0.026, 0.020, 0.236),
      rx=-24.0, ry=6.0, cols=glove_cols)
    B(m, 0.012, 0.013, 0.026, leather_hi, (-0.025, 0.034, 0.260),
      rx=-10.0, ry=10.0, cols=glove_cols)
    # Tapered gloved wrist + matte strap -> angled Guard coat forearm
    T(m, (-0.024, -0.024, 0.214), (-0.042, -0.046, 0.174),
      0.022, 0.026, 0.025, 0.028, leather, sides=6)
    T(m, (-0.039, -0.042, 0.180), (-0.048, -0.053, 0.162),
      0.027, 0.030, 0.028, 0.031, strap, sides=6)
    # Coat cuff + tapered forearm sloping naturally down-left toward the shoulder
    T(m, (-0.046, -0.050, 0.166), (-0.068, -0.078, 0.118),
      0.033, 0.035, 0.037, 0.039, cuff, sides=8)
    T(m, (-0.066, -0.075, 0.122), (-0.195, -0.235, -0.145),
      0.037, 0.039, 0.048, 0.050, coat, sides=8)
    # Subtle red decree band high on the left coat forearm
    T(m, (-0.132, -0.156, -0.012), (-0.152, -0.181, -0.054),
      0.044, 0.046, 0.046, 0.048, armband, sides=8, cap0=False, cap1=False)
    return m


def _vm_asset_rhand(m):
    """Articulated right firing glove + Guard coat forearm gripping the K93D."""
    B = _vm_box_rot
    T = _vm_tapered_limb
    leather = (24, 26, 30)
    leather_hi = (36, 40, 46)
    knuckle = (44, 48, 56)
    strap = (54, 58, 66)
    coat = (26, 28, 32)
    cuff = (34, 37, 43)
    glove_cols = {"top": leather_hi, "bottom": (16, 18, 21)}

    # ── RIGHT FIRING HAND (pistol grip at z ~-0.175..-0.065, angled ~22 deg) ──
    # Contoured palm snug around the right & back strap of the pistol grip
    B(m, 0.024, 0.060, 0.054, leather, (0.018, -0.072, -0.120),
      rx=-22.0, ry=6.0, rz=-8.0, cols=glove_cols)
    # Webbing / backstrap wrap joining palm and thumb behind the grip tang
    B(m, 0.036, 0.056, 0.022, leather, (0.002, -0.068, -0.144),
      rx=-22.0, cols=glove_cols)
    # Back-of-hand knuckle pad
    B(m, 0.012, 0.052, 0.020, knuckle, (0.028, -0.066, -0.112),
      rx=-22.0, ry=10.0, rz=-8.0)
    # Extended index finger reaching forward onto the trigger
    B(m, 0.012, 0.013, 0.044, leather, (0.018, -0.030, -0.068),
      rx=-8.0, ry=-10.0, cols=glove_cols)
    B(m, 0.011, 0.012, 0.028, leather_hi, (0.008, -0.020, -0.032),
      rx=-4.0, ry=-28.0, cols=glove_cols)
    # Three curled fingers wrapping around the front strap of the pistol grip
    for i in range(3):
        fy = -0.056 - i * 0.018
        fz = -0.076 - i * 0.008
        B(m, 0.034, 0.0135, 0.016, leather, (0.002, fy, fz),
          rx=-20.0, cols=glove_cols)
    # Thumb wrapping cleanly over the left backstrap behind the safety selector
    B(m, 0.014, 0.015, 0.034, leather, (-0.018, -0.044, -0.106),
      rx=-16.0, ry=-12.0, cols=glove_cols)
    # Gloved wrist + strap -> angled right Guard coat forearm tucked below stock
    T(m, (0.020, -0.088, -0.148), (0.036, -0.114, -0.188),
      0.023, 0.026, 0.026, 0.029, leather, sides=6)
    T(m, (0.032, -0.108, -0.178), (0.040, -0.120, -0.196),
      0.028, 0.031, 0.029, 0.032, strap, sides=6)
    T(m, (0.038, -0.118, -0.192), (0.056, -0.146, -0.236),
      0.033, 0.035, 0.037, 0.039, cuff, sides=8)
    T(m, (0.054, -0.142, -0.232), (0.145, -0.270, -0.455),
      0.037, 0.039, 0.048, 0.050, coat, sides=8)


_VM_ASSET = None
_VM_BOLT_SHIFT = None
# A touch of cool lift so the black-anodised viewmodel still separates from
# the night behind it.
_VM_TINT = ((128, 142, 164), 0.20)
_RETICLE = None


def _reticle_image():
    """The K93D's projected holographic reticle (assets/3D, keyed to alpha).

    Falls back to a drawn ring/dot so a missing derived PNG still leaves the
    optic usable instead of showing an empty housing.
    """
    global _RETICLE
    if _RETICLE is not None:
        return _RETICLE
    path = resource_path(os.path.join("assets", "3D", "K93D_reticle.png"))
    try:
        img = load_image(path)   # D5: the single raw-load chokepoint (engine.assets)
        try:
            img = img.convert_alpha()
        except Exception:
            pass
    except Exception:
        img = pygame.Surface((128, 128), pygame.SRCALPHA)
        pygame.draw.circle(img, (70, 240, 200), (64, 64), 34, 3)
        pygame.draw.circle(img, (170, 255, 230), (64, 64), 4)
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            pygame.draw.line(img, (70, 240, 200),
                             (64 + dx * 30, 64 + dy * 30),
                             (64 + dx * 40, 64 + dy * 40), 3)
    _RETICLE = img
    return img


def _viewmodel_asset():
    """First authored 3D weapon asset (tools/ae_import_k93d.py).

    Splits receiver (+ right firing hand), magazine, and left support hand so
    the magazine can eject/swap cleanly and the left hand physically inserts a
    fresh magazine and racks the charging handle during reloads.
    """
    global _VM_ASSET, _VM_BOLT_SHIFT
    if _VM_ASSET is False:
        return None
    if _VM_ASSET is not None:
        return _VM_ASSET
    import json

    from engine3d.core import Mesh
    from game.render3d_bridge import MESHES_DIR

    path = os.path.join(MESHES_DIR, "k93d.mesh.json")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except OSError:
        _VM_ASSET = False
        return None
    if data.get("schema") != "ae.mesh/1":
        raise ValueError("%s: schema must be ae.mesh/1" % path)
    raw_faces = data["faces"]
    orig_verts = [tuple(float(c) for c in v) for v in data["verts"]]
    meta = data.get("meta", {})
    mag_set = {fi for fi in meta.get("mag_faces", ()) if 0 <= fi < len(raw_faces)}

    m = Mesh()
    m.verts = list(orig_verts)
    m.faces = [
        (tuple(f[0]), tuple(f[1]), 2, True, False)
        for fi, f in enumerate(raw_faces) if fi not in mag_set
    ]
    sight = tuple(float(c) for c in meta.get("sight", (0.0, 0.191, -0.010)))
    muzzle = tuple(float(c) for c in meta.get("muzzle", (0.0, 0.086, 0.422)))
    glass_size = tuple(float(c) for c in meta.get("glass_size", (0.040, 0.050)))
    _vm_asset_rhand(m)

    # Extract magazine as its own compact sub-mesh + measure its exact chute axis.
    mag_mesh = None
    mag_axis = (0.0, -0.963, 0.270)
    mag_grip = (0.0, -0.155, 0.130)
    if mag_set:
        mag_mesh = Mesh()
        vmap = {}
        for fi in sorted(mag_set):
            f = raw_faces[fi]
            idx = []
            for vi in f[0]:
                ni = vmap.get(vi)
                if ni is None:
                    ni = len(mag_mesh.verts)
                    vmap[vi] = ni
                    mag_mesh.verts.append(orig_verts[vi])
                idx.append(ni)
            mag_mesh.faces.append((tuple(idx), tuple(f[1]), 2, True, False))
        ys = [v[1] for v in mag_mesh.verts]
        y_lo, y_hi = min(ys), max(ys)
        span = max(1e-4, y_hi - y_lo)
        top_v = [v for v in mag_mesh.verts if v[1] >= y_hi - span * 0.22]
        bot_v = [v for v in mag_mesh.verts if v[1] <= y_lo + span * 0.22]
        tc = tuple(sum(v[k] for v in top_v) / max(1, len(top_v)) for k in range(3))
        bc = tuple(sum(v[k] for v in bot_v) / max(1, len(bot_v)) for k in range(3))
        dv = (bc[0] - tc[0], bc[1] - tc[1], bc[2] - tc[2])
        dl = math.sqrt(dv[0] * dv[0] + dv[1] * dv[1] + dv[2] * dv[2]) or 1.0
        mag_axis = (dv[0] / dl, dv[1] / dl, dv[2] / dl)
        mag_grip = (
            tc[0] + dv[0] * 0.56,
            tc[1] + dv[1] * 0.56,
            tc[2] + dv[2] * 0.56,
        )

    lhand_mesh = _vm_asset_lhand()
    bolt_shift = [0.0] * len(m.verts)
    bolt_faces = meta.get("bolt_faces", ())
    if bolt_faces:
        for fi in bolt_faces:
            if 0 <= fi < len(raw_faces):
                for vi in raw_faces[fi][0]:
                    if 0 <= vi < len(bolt_shift):
                        bolt_shift[vi] = 1.0
    else:
        for f in raw_faces:
            pts = [m.verts[vi] for vi in f[0]]
            n = len(pts)
            cx = sum(p[0] for p in pts) / n
            cy = sum(p[1] for p in pts) / n
            cz = sum(p[2] for p in pts) / n
            if cx < -0.0285 and 0.094 <= cy <= 0.113 and 0.160 <= cz <= 0.192:
                for vi in f[0]:
                    bolt_shift[vi] = 1.0
    _VM_BOLT_SHIFT = bolt_shift
    _VM_ASSET = (
        m, sight, muzzle, mag_mesh, glass_size, _reticle_image(),
        lhand_mesh, mag_axis, mag_grip,
    )
    return _VM_ASSET


_VM_CACHE = {}


def _vm_mesh(reloading=False, p=1.0):
    """The K9 as it is held: receiver, optic, handguard, mag, hands, sleeves.

    Face-level patterns are static, so the built mesh is cached: normal play
    reuses one mesh, and only reload frames (mag drop) rebuild it.
    """
    key = (bool(reloading), round(p, 2) if reloading else 1.0)
    cached = _VM_CACHE.get(key)
    if cached is not None:
        return cached
    from engine3d.core import Mesh
    m = Mesh()
    P = _vm_part
    C = _VM
    # Side/top overrides give each slab a readable form: dust-cover and rail
    # tops catch the fill light, undersides stay dark.
    metal_sides = {"top": (108, 114, 124), "bottom": (62, 66, 74)}
    poly_sides = {"top": (78, 82, 88), "bottom": (48, 50, 54)}
    wood_sides = {"top": (112, 78, 50), "bottom": (64, 44, 30)}
    # ── receiver ──
    P(m, 0.070, 0.095, 0.30, C["receiver"], (0.0, -0.010, 0.10),
      seg=0.025, tex=_vm_speckle, cols=metal_sides, skip=("bottom",))
    # side plate seam + panel screws (both sides, the camera sees the left)
    for sy in (-1.0, 1.0):
        P(m, 0.003, 0.006, 0.24, C["slot"], (sy * 0.037, -0.045, 0.08))
        for zz in (0.015, 0.19):
            P(m, 0.004, 0.009, 0.009, C["steel"], (sy * 0.037, 0.005, zz))
    # stamped marking on the near side
    for i in range(3):
        P(m, 0.002, 0.007, 0.005, C["mark"],
          (-0.037, -0.012, 0.055 + i * 0.011))
    P(m, 0.064, 0.055, 0.32, C["upper"], (0.0, 0.055, 0.11),
      seg=0.035, tex=_vm_speckle, cols=metal_sides, skip=("bottom",))
    P(m, 0.040, 0.016, 0.34, C["rail"], (0.0, 0.090, 0.11))
    for i in range(7):
        P(m, 0.036, 0.010, 0.008, C["steel"], (0.0, 0.101, -0.045 + i * 0.052))
    # dust-cover ribs (short cross ribs down both flanks)
    for i in range(4):
        for sy in (-1.0, 1.0):
            P(m, 0.003, 0.008, 0.010, C["slot"],
              (sy * 0.0325, 0.055, -0.01 + i * 0.058))
    P(m, 0.006, 0.028, 0.075, C["slot"], (0.036, 0.045, 0.10))     # ejection port
    P(m, 0.010, 0.012, 0.055, C["rail"], (0.040, 0.075, 0.02))     # charging handle
    # ── handguard ──
    P(m, 0.062, 0.078, 0.30, C["guard"], (0.0, 0.030, 0.40),
      seg=0.025, tex=_vm_polymer, cols=poly_sides,
      skip=("bottom", "back"))
    P(m, 0.066, 0.082, 0.010, C["steel"], (0.0, 0.030, 0.252))     # end cap
    P(m, 0.066, 0.082, 0.010, C["steel"], (0.0, 0.030, 0.548))     # end cap
    for i in range(4):
        for sx in (-0.033, 0.033):
            P(m, 0.003, 0.018, 0.040, C["slot"], (sx, 0.030, 0.285 + i * 0.075))
    P(m, 0.030, 0.012, 0.20, C["rail"], (0.0, -0.012, 0.40))
    # ── barrel / muzzle ──
    P(m, 0.026, 0.026, 0.24, C["barrel"], (0.0, 0.035, 0.63),
      seg=0.04, tex=_vm_bluing(0.51, 0.75), skip=("front", "back"))
    P(m, 0.032, 0.032, 0.006, C["steel"], (0.0, 0.035, 0.585))
    P(m, 0.032, 0.032, 0.006, C["steel"], (0.0, 0.035, 0.665))
    P(m, 0.036, 0.046, 0.050, C["steel"], (0.0, 0.045, 0.53))      # gas block
    P(m, 0.038, 0.038, 0.075, C["steel"], (0.0, 0.035, 0.795))     # brake
    P(m, 0.008, 0.030, 0.008, C["rail"], (0.0, 0.075, 0.775))      # front post
    # ── optic ──
    P(m, 0.030, 0.020, 0.090, C["rail"], (0.0, 0.105, 0.13))
    P(m, 0.046, 0.050, 0.105, C["optic"], (0.0, 0.135, 0.13))
    P(m, 0.040, 0.044, 0.008, C["lens"], (0.0, 0.135, 0.076))
    P(m, 0.006, 0.006, 0.004, C["dot"], (0.0, 0.135, 0.070), em=True)
    P(m, 0.014, 0.014, 0.020, C["rail"], (0.030, 0.135, 0.13))
    # ── magazine (ejects out, then fresh magazine rises in during a reload) ──
    mag_dy, mag_dz, show_mag = 0.0, 0.0, True
    if reloading:
        if p < 0.34:
            u = _smooth(0.16, 0.34, p)
            mag_dy, mag_dz = -0.34 * u, 0.09 * u
        elif p < 0.38:
            show_mag = False
        elif p < 0.58:
            u = 1.0 - _smooth(0.38, 0.58, p)
            mag_dy, mag_dz = -0.34 * u, 0.09 * u
    if show_mag:
        P(m, 0.048, 0.135, 0.075, C["mag"], (0.0, -0.115 + mag_dy, 0.045 + mag_dz), rx=-10.0,
          seg=0.02, tex=_vm_ribs, skip=("top",))
        P(m, 0.052, 0.014, 0.080, C["rail"], (0.0, -0.185 + mag_dy, 0.030 + mag_dz))
    # ── grip / trigger ──
    P(m, 0.044, 0.115, 0.070, C["grip"], (0.0, -0.115, -0.115), rx=14.0,
      seg=0.02, tex=_vm_stipple, skip=("top",))
    P(m, 0.048, 0.020, 0.075, C["rail"], (0.0, -0.170, -0.135))
    P(m, 0.026, 0.008, 0.070, C["rail"], (0.0, -0.062, -0.045))
    P(m, 0.008, 0.022, 0.008, C["steel"], (0.0, -0.052, -0.045))
    # ── stock ──
    P(m, 0.040, 0.040, 0.14, C["rail"], (0.0, 0.030, -0.10))
    P(m, 0.048, 0.080, 0.20, C["stock"], (0.0, 0.020, -0.26),
      seg=0.024, tex=_vm_grain, cols=wood_sides, skip=("back",))
    P(m, 0.046, 0.024, 0.13, C["stock"], (0.0, 0.070, -0.27),
      seg=0.03, tex=_vm_grain, cols=wood_sides)
    P(m, 0.050, 0.095, 0.028, C["rail"], (0.0, 0.015, -0.375))     # butt pad
    P(m, 0.012, 0.026, 0.026, C["steel"], (0.0, -0.045, -0.31))    # sling loop
    # ── right hand on the grip ──
    P(m, 0.078, 0.070, 0.080, C["glove"], (0.006, -0.135, -0.115))
    for i in range(3):
        P(m, 0.070, 0.015, 0.020, C["glove"], (0.002, -0.112 - i * 0.024, -0.152))
    P(m, 0.020, 0.016, 0.055, C["glove"], (0.030, -0.098, -0.125))
    P(m, 0.090, 0.090, 0.14, C["sleeve"], (0.030, -0.185, -0.235))
    # ── left hand under the handguard ──
    P(m, 0.080, 0.062, 0.095, C["glove"], (-0.004, -0.022, 0.40))
    for i in range(3):
        P(m, 0.016, 0.045, 0.018, C["glove"], (-0.030, 0.038, 0.36 + i * 0.040))
    P(m, 0.018, 0.014, 0.055, C["glove"], (-0.030, -0.032, 0.36))
    P(m, 0.085, 0.085, 0.16, C["sleeve"], (-0.030, -0.085, 0.30))
    # the viewmodel is always drawn from inside the near plane
    m.faces = [(idx, col, layer, True, em)
               for (idx, col, layer, _ds, em) in m.faces]
    if len(_VM_CACHE) > 48:
        _VM_CACHE.clear()
    _VM_CACHE[key] = m
    return m


def _volkov_at(t, delay=0.0):
    """(pos, mode, running_phase) for the scripted run.

    ``delay`` is the suppression lag: the animation clock stays on the wall
    clock, but his body is at where the run was ``delay`` seconds ago.  A
    pinned player therefore sees him lose the race to the carriage without
    losing the shot timing that the story depends on.
    """
    delay = clamp(float(delay), 0.0, VOLKOV_DELAY_MAX)
    pt = max(0.0, t - delay)
    keys = _V_KEYS
    x0 = x1 = keys[0][1]
    z0 = z1 = keys[0][2]
    u = 0.0
    at_end = True
    if pt <= keys[0][0]:
        x, z = keys[0][1], keys[0][2]
    elif pt >= keys[-1][0]:
        x, z = keys[-1][1], keys[-1][2]
    else:
        at_end = False
        idx = 0
        for i in range(len(keys) - 1):
            if keys[i][0] <= pt <= keys[i + 1][0]:
                idx = i
                break
        t0, x0, z0 = keys[idx]
        t1, x1, z1 = keys[idx + 1]
        u = _smooth(0, 1, (pt - t0) / max(1e-6, t1 - t0))
        x = x0 + (x1 - x0) * u
        z = z0 + (z1 - z0) * u
    ground = _ground_at(z)
    moving = (not at_end) and abs(x1 - x0) + abs(z1 - z0) > 0.4
    if t < 2.0:
        mode = "cover"
    elif t < HIT_AT:
        # brief pauses are authored as duplicate keyframes; a real stop in the
        # path reads as a crouch-and-check rather than a frozen run cycle.
        if at_end:
            stationary, was_move = True, False
        else:
            stationary = (t1 - t0) < 0.65
            was_move = abs(x1 - x0) + abs(z1 - z0) > 0.4
        mode = "run" if (moving and not stationary or was_move and u < 0.92) else "cover"
        if t > SHOT_AT - 0.55:
            mode = "run"
    else:
        mode = "hit"
    if t >= FALL_AT:
        mode = "fall"
    if t >= DOWN_AT:
        mode = "down"
    phase = t * 8.4
    return (x, ground, z), mode, phase


# ── death choreography ───────────────────────────────────────────────────
# One continuous track: recoil -> knees go -> sits back -> supine settle.
# The body only ever tips backward and only ever goes down: the earlier keys
# pitched him forward onto his knees and then back up and over, which read as
# falling one way, then the other.  Everything below is absolute-time driven
# so the camera, Biribel's hands and the probe all read the same body.
_VK_RECOIL = dict(spine=10, spine_r=-4, twist=4, head_p=-14, head_y=-4,
                  lsh_p=6, lsh_r=18, lel=28, rsh_p=18, rsh_r=12, rel=42,
                  lhip_p=20, lkn=40, rhip_p=13, rkn=34, body_p=-3, body_r=-2)
_VK_BUCKLE = dict(spine=30, spine_r=-6, twist=8, head_p=20, head_y=-8,
                  lsh_p=24, lsh_r=26, lel=52, rsh_p=38, rsh_r=20, rel=78,
                  lhip_p=54, lkn=96, rhip_p=32, rkn=76, body_p=-8, body_r=2)
_VK_CONTACT = dict(spine=30, spine_r=4, twist=10, head_p=10, head_y=10,
                   lsh_p=40, lsh_r=36, lel=48, rsh_p=44, rsh_r=24, rel=64,
                   lhip_p=68, lkn=112, rhip_p=44, rkn=96, body_p=-24, body_r=6)
_VK_LOWER = dict(spine=6, head_p=-4, head_y=55,
                 lsh_p=26, lsh_r=50, lel=28, rsh_p=20, rsh_r=44, rel=24,
                 lhip_p=56, lhip_r=12, lkn=96, rhip_p=40, rkn=76,
                 body_p=-52, body_r=6)
# Solved so his back is on the ballast with natural relaxed bent knees and resting arms.
_VK_SETTLED = dict(body_p=-84, body_r=4, spine=-6, head_p=-14, head_y=85,
                   lsh_p=22, lsh_r=54, lel=28, rsh_p=10, rsh_r=58, rel=24,
                   lhip_p=32, lhip_r=14, lkn=36, rhip_p=24, rhip_r=10, rkn=28)
# Brief tired glance/nod at the step right before the round lands.
_VK_STEP_GLANCE = dict(spine=8, spine_r=0, twist=-6, head_p=4, head_y=-16,
                       lsh_p=8, lsh_r=12, lel=18, rsh_p=12, rsh_r=12, rel=20,
                       lhip_p=12, lkn=22, rhip_p=8, rkn=18, body_p=0, body_r=0)
# Deep hunkered cover under suppressing fire: low squat, chin tucked, both
# forearms raised shielding head/neck (elbows flared clear of torso).
_VK_PINNED_COVER = dict(
    POSES["cover_tight"],
    spine=46.0, spine_r=4.0, twist=-10.0, head_p=28.0, head_y=-12.0,
    lsh_p=116.0, lsh_r=24.0, lel=116.0, rsh_p=112.0, rsh_r=24.0, rel=112.0,
    lhip_p=102.0, lkn=122.0, rhip_p=92.0, rkn=116.0, body_p=4.0, lift=0.0,
)
# The overrun death falls toward the train: a forward drop, not the catch.
_VK_FAIL_LOWER = dict(body_p=58, spine=10, head_p=-6, head_y=-10,
                      lsh_p=60, lsh_r=30, lel=30, rsh_p=50, rsh_r=24,
                      rel=34, lhip_p=30, lkn=60, rhip_p=20, rkn=44)
# Face turned aside and arms out of the way so the chest is on the ballast.
_VK_FAILED = dict(body_p=84, body_r=-8, spine=11, head_p=-20, head_y=70,
                  lsh_p=-6, lsh_r=44, lel=36, rsh_p=-2, rsh_r=32, rel=26,
                  lhip_p=-4, lhip_r=6, lkn=8, rhip_p=-2, rhip_r=10, rkn=12)

_DEATH_D = DOWN_AT - HIT_AT
# (seconds after the hit, relative size): three shrinking cold-air breath plumes
_BREATHS = ((2.20, 1.0), (3.80, 0.6), (5.40, 0.3))
_CIG_D = 3.00               # the cigarette slips from his lips into the snow
_SPRAY_O = (11.3, 0.8)    # x/z where the exit spray starts on the ballast
_VSUP_START = 0.55          # hands take the weight
_VSUP_FULL = _DEATH_D       # body is on the ballast


def _bump(d, a, peak, b):
    """0 -> 1 -> 0 over [a, b], smooth, peaking at ``peak``."""
    if d <= a or d >= b:
        return 0.0
    if d < peak:
        return _smooth(a, peak, d)
    return 1.0 - _smooth(peak, b, d)


def _keyed_pose(d, t):
    """Canon death pose plus the overlap that keeps it from reading as five
    blended keys: the head lags the recoil, the right hand goes out to
    break the fall, and the arms and head settle limp after contact.  Only
    arms, head_p and head_y move here, inside the death-beat gate's
    per-frame caps; the trunk, hips and root are the keys' alone."""
    p = dict(_keyed_pose_keys(d, t))
    if d <= 0.0:
        return p
    # head lags the recoil, then catches up with the buckle
    p["head_p"] = p.get("head_p", 0.0) - 9.0 * _bump(d, 0.02, 0.24, 0.62)
    # the right hand thrown out at the ballast, then let go
    reach = _bump(d, 0.38, 0.72, 1.40)
    p["rsh_p"] = p.get("rsh_p", 0.0) + 52.0 * reach
    p["rel"] = p.get("rel", 0.0) - 28.0 * reach
    # contact: the arms flop and the head rolls once, then nothing
    if d > 1.10:
        u = d - 1.10
        w = math.exp(-u / 0.32) * math.sin(u * 2.0 * math.pi * 1.6)
        p["lel"] = p.get("lel", 0.0) + 10.0 * w
        p["rel"] = p.get("rel", 0.0) + 12.0 * w
        p["head_y"] = p.get("head_y", 0.0) + 5.0 * w
    return p


def _keyed_pose_keys(d, t):
    """The canon death keys at ``d`` seconds after the hit."""
    start = _VK_STEP_GLANCE
    if d <= 0.0:
        return start
    if d < 0.14:
        return blend(start, _VK_RECOIL, _smooth(0.0, 0.14, d))
    if d < 0.45:
        return blend(_VK_RECOIL, _VK_BUCKLE, _smooth(0.14, 0.45, d))
    if d < 0.70:
        return blend(_VK_BUCKLE, _VK_CONTACT, _smooth(0.45, 0.70, d))
    if d < 1.15:
        return blend(_VK_CONTACT, _VK_LOWER, _smooth(0.70, 1.15, d))
    if d < _DEATH_D:
        return blend(_VK_LOWER, _VK_SETTLED, _smooth(1.15, _DEATH_D, d))
    p = dict(_VK_SETTLED)
    # Wordless: three breaths, each smaller than the last, then nothing.
    for d0, amp in _BREATHS:
        if d0 <= d <= d0 + 0.60:
            k = math.sin((d - d0) / 0.60 * math.pi) * amp
            p["spine"] = p.get("spine", 0.0) + 1.2 * k
            p["head_p"] = p.get("head_p", 0.0) - 1.5 * k
    return p


def _fail_pose(d, t):
    """Overrun death: same recoil/buckle, then a forward fall."""
    # The overrun starts at the signal shot (SHOT_AT), not HIT_AT: freeze the
    # run exactly where the last live frame left it.
    run = pose_run(SHOT_AT * 8.4, lean=20)
    if d <= 0.0:
        return run
    if d < 0.14:
        return blend(run, _VK_RECOIL, _smooth(0.0, 0.14, d))
    if d < 0.45:
        return blend(_VK_RECOIL, _VK_BUCKLE, _smooth(0.14, 0.45, d))
    if d < 0.90:
        return blend(_VK_BUCKLE, _VK_FAIL_LOWER, _smooth(0.45, 0.90, d))
    if d < _DEATH_D:
        return blend(_VK_FAIL_LOWER, _VK_FAILED, _smooth(0.90, _DEATH_D, d))
    return dict(_VK_FAILED)


def _volkov_death_state(t, delay=0.0):
    """(pos, pose, yaw, joints) for the canon death at absolute time ``t``.

    The root drifts onto the ballast and the pose is continuous.  There is
    no support lift: it held the whole body, feet included, off the ground
    while it fell, and Biribel's hands already follow the chest joint.
    """
    d = max(0.0, t - HIT_AT)
    hit, _mode, phase = _volkov_at(HIT_AT, delay)
    ahead, _m, _p = _volkov_at(min(HIT_AT + 0.25, DURATION), delay)
    yaw0 = _w.yaw_to(hit, ahead)
    catch_yaw = _w.yaw_to(hit, (12.0, 0.0, 1.25))
    sup = _smooth(_VSUP_START, _VSUP_FULL, d)
    yaw = _w.yaw_mix(yaw0, catch_yaw, 0.12 * sup)
    x = hit[0] + 0.10 * sup
    z = hit[2] + (0.20 - hit[2]) * sup
    pos = (x, _ground_at(z), z)
    pose = _keyed_pose(d, t)
    _pl, joints, _root = _hum("volkov").pose_world(pose, pos, yaw, rifle_on=False)
    return pos, pose, yaw, joints


def _volkov_fail_state(d, t, fail_pos, fail_yaw, delay=0.0):
    """(pos, pose, yaw, joints) for the overrun death, frozen at fail_pos."""
    ahead, _m, _p = _volkov_at(min(SHOT_AT + 0.25, DURATION), delay)
    run_yaw = _w.yaw_to(fail_pos, ahead)
    yaw = _w.yaw_mix(run_yaw, fail_yaw, _smooth(0.0, 0.42, d))
    pos = (fail_pos[0], _ground_at(fail_pos[2]), fail_pos[2])
    pose = _fail_pose(d, t)
    pose["lift"] = 0.0
    hum = _hum("volkov")
    _pl, joints, _root = hum.pose_world(pose, pos, yaw, rifle_on=False)
    return pos, pose, yaw, joints


def _volkov_pose(mode, phase, t):
    if mode == "cover":
        if t >= SHOT_AT + 0.70 and t < HIT_AT:
            k = _smooth(SHOT_AT + 0.70, SHOT_AT + 1.05, t)
            p = blend(pose_run(phase, lean=16), _VK_STEP_GLANCE, k)
            # Brief tired nod toward Biribel right before the round lands
            nod = _bump(t - SHOT_AT, 1.05, 1.24, 1.44)
            p["head_p"] = p.get("head_p", 0.0) + 10.0 * nod
            return p
        return dict(POSES["cover"])
    if mode == "run":
        if t >= SHOT_AT + 0.70 and t < HIT_AT:
            k = _smooth(SHOT_AT + 0.70, SHOT_AT + 1.05, t)
            return blend(pose_run(phase, lean=18), _VK_STEP_GLANCE, k)
        return pose_run(phase, lean=20)
    return _keyed_pose(max(0.0, t - HIT_AT), t)


def _volkov_flinch_k(age):
    """Asymmetric flinch envelope (0..1): fast 70 ms snap, damped 480 ms settle."""
    if age < 0.0 or age >= 0.55:
        return 0.0
    if age < 0.07:
        return _smooth(0.0, 0.07, age)
    return (1.0 - _smooth(0.07, 0.55, age)) ** 1.4


def _apply_volkov_pinned(pose, mode, t, pin_k, flinch_k, motion=1.0):
    """Layer readable pinned-under-fire animation over cover or sprint poses."""
    if pin_k <= 0.01 and flinch_k <= 0.01:
        return pose
    p = dict(pose)
    if mode == "cover":
        hunk = dict(_VK_PINNED_COVER)
        # Tense breathing + slight shoulder tremble while pinned in cover.
        heave = math.sin(t * 7.2) * motion
        hunk["spine"] += 2.2 * heave
        hunk["lsh_p"] += 2.5 * heave
        hunk["rsh_p"] += 2.5 * heave
        # Brief cautious peek every ~2.4 s when no round just hit beside him.
        cy = (t % 2.4) / 2.4
        peek = _bump(cy, 0.55, 0.72, 0.90) * (1.0 - flinch_k) * motion
        if peek > 0.0:
            hunk["spine"] -= 10.0 * peek
            hunk["head_p"] -= 16.0 * peek
            hunk["head_y"] += 18.0 * peek
            hunk["lsh_p"] -= 12.0 * peek
            hunk["rsh_p"] -= 10.0 * peek
        p = blend(p, hunk, pin_k)
    else:
        # Low combat crouch-sprint: drops CoM, tucks chin, left arm shields head.
        p["spine"] = p.get("spine", 20.0) + (44.0 - p.get("spine", 20.0)) * pin_k
        p["head_p"] = p.get("head_p", 0.0) + 18.0 * pin_k
        p["lhip_p"] = p.get("lhip_p", 0.0) + 28.0 * pin_k
        p["rhip_p"] = p.get("rhip_p", 0.0) + 28.0 * pin_k
        p["lkn"] = min(124.0, p.get("lkn", 0.0) + 38.0 * pin_k)
        p["rkn"] = min(124.0, p.get("rkn", 0.0) + 38.0 * pin_k)
        p["lsh_p"] = p.get("lsh_p", 0.0) + (114.0 - p.get("lsh_p", 0.0)) * pin_k
        p["lsh_r"] = p.get("lsh_r", 0.0) + (24.0 - p.get("lsh_r", 0.0)) * pin_k
        p["lel"] = p.get("lel", 0.0) + (112.0 - p.get("lel", 0.0)) * pin_k
        p["rel"] = p.get("rel", 0.0) + (70.0 - p.get("rel", 0.0)) * pin_k
    if flinch_k > 0.01:
        p["spine"] = p.get("spine", 0.0) + 11.0 * flinch_k
        p["spine_r"] = p.get("spine_r", 0.0) + 7.0 * flinch_k
        p["head_p"] = p.get("head_p", 0.0) + 14.0 * flinch_k
        p["lsh_p"] = p.get("lsh_p", 0.0) + 12.0 * flinch_k
        p["rsh_p"] = p.get("rsh_p", 0.0) + 12.0 * flinch_k
        p["lel"] = min(132.0, p.get("lel", 0.0) + 10.0 * flinch_k)
        p["rel"] = min(132.0, p.get("rel", 0.0) + 10.0 * flinch_k)
    return p


# ── Biribel's catch ──────────────────────────────────────────────────────
_BIRI_BRACE = dict(POSES["kneel"], spine=34, head_p=18,
                   lsh_p=52, lel=48, rsh_p=44, rel=52)
# Leans over Volkov looking DOWN into his face (head_p positive = nod down).
_BIRI_HOLD = dict(POSES["kneel"], spine=42, head_p=6,
                  lhip_p=96, lkn=112, rhip_p=-10, rkn=108,
                  lsh_p=40, lel=45, rsh_p=36, rel=50)
# Yard3D opening rig yaw for START_YAW = 27.0 (facing the siding & Signal Box).
_YARD_BODY_YAW = 153.0


def _look_angles(pos, yaw, target, twist_max=24.0, head_max=46.0, share=0.35):
    rel = (_w.yaw_to(pos, target) - yaw + 180.0) % 360.0 - 180.0
    tw = clamp(rel * share, -twist_max, twist_max)
    return tw, clamp(rel - tw, -head_max, head_max)


def catch_right_target(chest, c):
    """World target of Biribel's right hand ``c`` cine-seconds in: the
    shoulder/chest grip, then eased off before The Turn."""
    r_target = (chest[0] + 0.22, chest[1] + 0.08, chest[2] + 0.12)
    lift = _smooth(CINE_SHOT3_END - 0.5, CINE_SHOT3_END + 0.2, c)
    if lift > 0.0:
        up = (chest[0] + 0.16, chest[1] + 0.40, chest[2] + 0.14)
        r_target = tuple(r_target[i] + (up[i] - r_target[i]) * lift
                         for i in range(3))
    return r_target


def _biribel_catch_state(t, vstate):
    """Grounded approach, side vigil, Turn reaction, and Rise to Yard3D."""
    c = t - SHOT_AT
    if c < BIRI_RUN_AT:
        return None
    vpos, _vpose, _vyaw, vj = vstate
    hum = _hum(("biribel", OUTFIT_GUARD))
    route = _cache.get("biri_route")
    if route is None:
        route = _w.path([(16.4, 1.45), (14.7, 1.28), (13.85, 1.18),
                         (12.95, 0.85), (12.45, 0.62)], smooth=0.10)
        _cache["biri_route"] = route
    u = clamp((c - BIRI_RUN_AT) / (BIRI_ARRIVE - BIRI_RUN_AT), 0.0, 1.0)
    dist = route.length * (1.0 - (1.0 - u) ** 1.6)
    (rx, _ry, rz), yaw = route(dist)
    pos = (rx, _ground_at(rz), rz)
    pose = pose_run(dist / 2.1 * 2.0 * math.pi, lean=24 + 10 * u)
    pose["rifle_p"] = 0.0
    if c >= 2.55:
        ks = _smooth(2.55, 2.95, c)
        down = 1.0 - _smooth(0.35, 0.90, vj["chest"][1])
        x = pos[0] + (12.20 + 0.35 * (1.0 - down) - pos[0]) * ks
        z = pos[2] + (0.55 - pos[2]) * ks
        pos = (x, _ground_at(z), z)
    if c >= 2.50:
        k = _smooth(2.50, 2.90, c)
        chest_t = (vj["chest"][0], 0.0, vj["chest"][2])
        pose = blend(pose, _BIRI_BRACE, k)
        yaw = _w.yaw_mix(yaw, _w.yaw_to(pos, chest_t), k)
    if c >= 2.70:
        pose = blend(pose, _BIRI_HOLD, _smooth(2.70, 3.05, c))
    if c >= 3.90 and c < CINE_SHOT3_END:
        k = _smooth(3.90, 4.7, c) * (1.0 - _smooth(CINE_SHOT3_END - 0.5,
                                                     CINE_SHOT3_END, c))
        heave = math.sin(c * 2.1) + 0.40 * math.sin(c * 4.7 + 1.1)
        pose["spine"] = pose.get("spine", 0.0) + 2.2 * heave * k
        pose["head_p"] = pose.get("head_p", 0.0) + 2.6 * heave * k
    pos = (pos[0], _ground_at(pos[2]), pos[2])
    if c >= 2.65 and c < CINE_SHOT3_END:
        k = _smooth(2.65, 3.10, c) * (1.0 - _smooth(CINE_SHOT3_END - 0.4,
                                                     CINE_SHOT3_END, c))
        tw, hy = _look_angles(pos, yaw, vj["head"])
        pose["twist"] = pose.get("twist", 0.0) + tw * k
        pose["head_y"] = pose.get("head_y", 0.0) + hy * k
    # Shot 4 (The Turn): release the body and straighten onto his knees,
    # eyes snapping upward toward the signal tower.
    rise = _smooth(CINE_SHOT3_END, CINE_SHOT3_END + 0.75, c)
    if rise > 0.0:
        pose = blend(pose, POSES["kneel"], rise)
    kr_r = _smooth(2.60, 3.05, c) * (1.0 - rise) * \
        (1.0 - _smooth(0.32, 0.50, vj["chest"][1]))
    if kr_r > 0.0:
        r_target = catch_right_target(vj["chest"], c)
        pr = _w.reach(hum, pose, "r", r_target, pos, yaw)
        pose = blend(pose, pr, kr_r)
    kr_l = _smooth(2.65, 3.10, c) * (1.0 - rise)
    if kr_l > 0.0:
        hand = vj["lhand"]
        l_target = (hand[0] + 0.02, hand[1] + 0.02, hand[2] + 0.04)
        pl = _w.reach(hum, pose, "l", l_target, pos, yaw,
                      pole=(0.45, -0.35, 0.85))
        pose = blend(pose, pl, kr_l)
    if c >= CINE_SHOT3_END:
        look = _smooth(CINE_SHOT3_END + 0.12, CINE_SHOT3_END + 0.72, c) * (
            1.0 - _smooth(CINE_SHOT5_END, CINE_SHOT5_END + 0.45, c))
        if look > 0.0:
            tw, hy = _look_angles(pos, yaw, TOWER_KNEE, twist_max=22.0,
                                  head_max=56.0, share=0.45)
            pose["twist"] = pose.get("twist", 0.0) + tw * look
            pose["head_y"] = pose.get("head_y", 0.0) + hy * look
            pose["head_p"] = pose.get("head_p", 0.0) - 16.0 * look
            # Settle the chin slightly down into a hard glare at the tower
            pose["head_p"] += 6.0 * _smooth(CINE_SHOT3_END + 0.65,
                                            CINE_SHOT3_END + 1.05, c)
    # Shot 6 (Rise & Handoff to Yard3D): stand up from Volkov's body, turn
    # toward the siding/Signal Box (_YARD_BODY_YAW = 153 deg matching Yard3D's
    # START_YAW=27), step to START_POS (12.0, 0.04, -0.9), and bring the K9
    # smoothly into a solved two-handed tactical hold with a bolt-rack beat.
    if c >= CINE_SHOT5_END:
        stand = _smooth(CINE_SHOT5_END, CINE_SHOT5_END + 1.15, c)
        aim_k = _smooth(CINE_SHOT5_END + 1.05, CINE_SHOT5_END + 2.15, c)
        k9_hum = _hum(("biribel", OUTFIT_GUARD), flags=("rifle",))
        ready_base = dict(POSES["stand"], spine=6.0, twist=18.0, head_y=-16.0,
                          head_p=2.0, lhip_p=10.0, lkn=14.0, rhip_p=-8.0, rkn=12.0)
        aim_base = dict(POSES["stand"], spine=10.0, twist=28.0, head_y=-24.0,
                        head_p=4.0, lhip_p=12.0, lkn=16.0, rhip_p=-10.0, rkn=14.0)
        k9_ready = _hold_cached(k9_hum, ready_base, "k9", "ready",
                                key=("biri_train_k9", "ready"))
        k9_aim = _hold_cached(k9_hum, aim_base, "k9", "aim",
                              key=("biri_train_k9", "aim"))
        held = blend(k9_ready, k9_aim, aim_k)
        # Subtle charging-handle rack timed to the rifle_rack cue (18.85 s)
        rack = _bump(c, CINE_SHOT5_END + 0.72, CINE_SHOT5_END + 0.92,
                     CINE_SHOT5_END + 1.18)
        if rack > 0.0:
            held = dict(held)
            held["lsh_p"] = held.get("lsh_p", 0.0) - 10.0 * rack
            held["lel"] = held.get("lel", 0.0) + 18.0 * rack
            held["rifle_p"] = held.get("rifle_p", 0.0) - 5.0 * rack
        pose = blend(pose, held, stand)
        step = _smooth(CINE_SHOT5_END + 0.40, CINE_SHOT5_END + 2.40, c)
        if 0.02 < step < 0.98:
            gait = pose_run(step * math.pi * 2.4, lean=8.0)
            leg_w = math.sin(step * math.pi) * 0.55
            for lk in ("lhip_p", "lkn", "rhip_p", "rkn", "lank", "rank"):
                pose[lk] = pose.get(lk, 0.0) + (gait.get(lk, 0.0) - pose.get(lk, 0.0)) * leg_w
        sx = pos[0] + (12.0 - pos[0]) * step
        sz = pos[2] + (-0.9 - pos[2]) * step
        pos = (sx, _ground_at(sz), sz)
        yaw = _w.yaw_mix(yaw, _YARD_BODY_YAW, stand)
    return pos, yaw, pose


def _ray_sphere(origin, d, centre, radius):
    ox, oy, oz = origin[0] - centre[0], origin[1] - centre[1], origin[2] - centre[2]
    b = ox * d[0] + oy * d[1] + oz * d[2]
    c = ox * ox + oy * oy + oz * oz - radius * radius
    disc = b * b - c
    if disc < 0:
        return None
    s = math.sqrt(disc)
    hit = -b - s
    if hit < 0:
        hit = -b + s
    return hit if hit > 0 else None


def _ray_aabb(origin, d, lo, hi):
    tmin, tmax = 0.0, 1e9
    for i in range(3):
        if abs(d[i]) < 1e-9:
            if origin[i] < lo[i] or origin[i] > hi[i]:
                return None
        else:
            inv = 1.0 / d[i]
            t1 = (lo[i] - origin[i]) * inv
            t2 = (hi[i] - origin[i]) * inv
            if t1 > t2:
                t1, t2 = t2, t1
            tmin = max(tmin, t1)
            tmax = min(tmax, t2)
            if tmin > tmax:
                return None
    return tmin if tmax > 0 else None


def _forward(yaw_deg, pitch_deg):
    y = math.radians(yaw_deg)
    p = math.radians(pitch_deg)
    cp = math.cos(p)
    return (math.sin(y) * cp, math.sin(p), -math.cos(y) * cp)


def _right(yaw_deg):
    y = math.radians(yaw_deg)
    return (math.cos(y), 0.0, math.sin(y))


PANEL = (6, 9, 14, 200)
EDGE = (96, 106, 122)
ACCENT = (198, 156, 74)
hudcache = {}

def panel(w, h, accent=None):
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    surf.fill(PANEL)
    c, L = EDGE, 10
    for x, y, dx, dy in ((0, 0, 1, 1), (w - 1, 0, -1, 1),
                          (0, h - 1, 1, -1), (w - 1, h - 1, -1, -1)):
        pygame.draw.line(surf, c, (x, y), (x + dx * L, y))
        pygame.draw.line(surf, c, (x, y), (x, y + dy * L))
    if accent:
        pygame.draw.rect(surf, accent, (0, 6, 3, h - 12))
    return surf

def _prewarm_ambience():
    """The world-ambience loops and gusts build on first play (a wind gust is
    ~50 ms); make them at load, not mid-fight."""
    try:
        from core import ambience
        from .meta import MISSION6_KEY
        ambience.prewarm(MISSION6_KEY)
    except Exception:
        pass


def hurtvignette():
    """Pre-rendered radial red-black vignette (one gradient, cached)."""
    v = hudcache.get("hurt")
    if v is None:
        v = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        try:
            import numpy as np
            ys, xs = np.mgrid[0:HEIGHT, 0:WIDTH].astype(np.float32)
            nx = (xs - WIDTH * 0.5) / (WIDTH * 0.5)
            ny = (ys - HEIGHT * 0.5) / (HEIGHT * 0.5)
            rr = np.sqrt(nx * nx * 0.80 + ny * ny * 1.05)
            a = np.clip((rr - 0.42) / 0.78, 0.0, 1.0) ** 1.7
            rgb = pygame.surfarray.pixels3d(v)
            rgb[..., 0] = 128
            rgb[..., 1] = 10
            rgb[..., 2] = 12
            del rgb
            al = pygame.surfarray.pixels_alpha(v)
            al[:] = (a.T * 205.0).astype(np.uint8)
            del al
        except Exception:
            steps = 24
            for i in range(steps):
                al = int(110 * (1 - i / float(steps)))
                pygame.draw.rect(v, (150, 18, 18, al),
                                 (i * 4, i * 4, WIDTH - i * 8, HEIGHT - i * 8), 4)
        hudcache["hurt"] = v
    return v


class TrainScene:
    """Singleton scene state (one process-wide instance, see module API)."""

    def __init__(self):
        self.started = False
        self.done = False
        self.t = 0.0
        self.firing = False
        self.aiming = False
        self.ads = 0.0
        self.reloading = False
        self.reload_t = 0.0
        self.reload_empty = False
        self.reload_total = RELOAD_EMPTY
        self.reload_mag_in = False
        self.firing_held_during_reload = False
        self.last_fire = -9.0
        self.yaw = BASE_YAW
        self.pitch = BASE_PITCH
        self.kick = 0.0
        self.shake = 0.0
        self.hurt = 0.0
        self.hit_mark = -9.0
        self.flash_t = -9.0
        self.tracers = []
        self.sparks = []
        self.last_hit_head = False
        self.recoil_p = 0.0         # view climb (deg) that recovers when firing stops
        self.recoil_y = 0.0
        self.spread = 0.0           # bloom (deg) over a sustained burst
        self.hit_kind = "hit"       # hit-marker flavour: hit / kill / head
        self.brass = []
        self.decals = []
        self._decal_sig = None      # GL: decals the packed chunk below holds
        self._decal_pack = {}
        self._decal_rows = None
        self._vm_overlay_bounds = None
        self._vm_cover = None
        self._vm_cover_ads = None
        self._vm_cover_reloading = False
        self.impacts = []
        self.dmg_marks = []         # (t, bearing deg) of rounds that hurt
        self.tinks = []             # clock times a casing first hits the deck
        self.spawn_puffs = []
        self.guards = []
        self.audio = None
        self._ev = set()
        self._fired_events = set()
        self._frame = 0
        # Platform pressure / consequences.
        self.volkov_delay = 0.0
        self.volkov_pinned = False
        self.volkov_pin_k = 0.0
        self.volkov_flinch_t = -9.0
        self.volkov_threats = 0
        self.overrun = False
        self.kills = 0
        self.dying = False
        self.death_t = 0.0
        self.death_requested = False
        self.death_yaw = BASE_YAW
        self.death_pitch = BASE_PITCH
        self.death_eye0 = None
        self.cleared_t = -9.0
        self.fall_shift = 0.0
        self.volkov_failed = False
        self.fail_t = 0.0
        self.fail_requested = False
        self.fail_pos = None
        self.fail_yaw = BASE_YAW
        self.cine_pending_shot = False
        self.ucilev_fired = False
        self.ucilev_fire_t = -9.0
        self._clear_warned = False
        self._overrun_warned = False
        self._vstate = None
        self._bstate = None
        self._fstate = None
        # Tactical cover movement, viewmodel sway inertia & setpiece props
        self.lat = 0.0
        self.crouch = 0.0
        self.lean_roll = 0.0
        self.sway_x = 0.0
        self.sway_y = 0.0
        self.barrel_heat = 0.0
        self._last_hurt_t = -9.0
        self._cover_hint_uses = 0
        self._was_crouched = False
        self.props = _tc.TrainCombatProps()

    # ── lifecycle ──────────────────────────────────────────────────────
    def begin(self, stage_resume=False):
        if self.started and not self.done:
            return False
        self.reset()
        self.started = True
        self.done = False
        self.t = 0.0
        _perf.watchdog_reset()
        STATE.m6_train_active = True
        STATE.m6_train_time = 0.0
        STATE.m6_train_result = None
        STATE.m6_train_overrun = False
        STATE.m6_train_guards_left = 0
        STATE.m6_train_death = False
        STATE.m6_volkov_dead = False
        # Guarantee enough K-9 ammo for the stretched 3-act firefight
        mag_sz = int(getattr(STATE, "k9_mag_size", 30) or 30)
        if getattr(STATE, "k9_ammo_in_mag", 0) < mag_sz // 2:
            STATE.k9_ammo_in_mag = mag_sz
        STATE.k9_spare_mags = max(int(getattr(STATE, "k9_spare_mags", 0)), 6)
        try:
            from . import yard_hud as _uh
            _uh.reset_hud()
        except Exception:
            pass
        self.guards = [_make_guard(i, s) for i, s in enumerate(_GUARD_SLOTS)]
        if STATE.player is not None:
            self.yaw = BASE_YAW
            self.pitch = BASE_PITCH
        try:
            from .m6_audio import M6TrainAudio  # lazy: audio is mission-owned
            self.audio = M6TrainAudio(audio)
            self.audio.start()
            self.audio.warm()          # synthesise the one-shots now, not mid-fight
        except Exception:
            self.audio = None
        try:
            if pygame.display.get_init():
                pygame.mouse.set_pos((WIDTH // 2, HEIGHT // 2))
        except Exception:
            pass
        self._grab(True)
        try:
            self.prepare()
        except Exception:
            pass
        return True

    def _grab(self, on):
        try:
            from mobile import is_android as _is_android
            if _is_android():
                return
        except Exception:
            pass
        try:
            if pygame.display.get_init() and pygame.display.get_surface() is not None:
                pygame.event.set_grab(bool(on))
                pygame.mouse.set_visible(not on)
                pygame.mouse.get_rel()
        except Exception:
            pass

    def prepare(self):
        _renderer()
        hurtvignette()          # built here, not on the frame of the first hit (~40 ms)
        _fire3d.prewarm()       # bake flame/smoke/ember plates before the fight
        _hum(("biribel", OUTFIT_GUARD))
        _hum("volkov")
        _hum("ucilev")
        for kind in _GUARD_KINDS:
            _hum(("guard", kind))
            _hold_cached(_w.hum(("guard", kind), True), POSES["ready"],
                         "rifle", "ready", key=("guard", kind))
        try:
            for name in ("m6_train_idle", "m6_wind_bed", "gunshot",
                         "bullet_impact", "bullet_impact_enemy", "empty_click",
                         "reload", "m6_rifle_crack", "m6_doors_close",
                         "m6_train_depart", "m6_breath"):
                audio.get_sound(name)
        except Exception:
            pass
        _prewarm_ambience()
        self._warm_up()

    def _warm_up(self):
        """Pay the first-draw bill while the stage is still loading: shaders
        and FBO, the static set bake, every actor rig template, and the
        post-cut live-set memo (the cut used to stall on that rebuild)."""
        try:
            r = _renderer()
            scratch = _cache.get("warm_surface")
            if scratch is None or scratch.get_size() != (WIDTH, HEIGHT):
                scratch = _cache["warm_surface"] = pygame.Surface((WIDTH, HEIGHT))
            self.t = 0.0
            self.draw(scratch)
            # Resolve the render scale here, never mid-fight: every step of the
            # measurement re-bakes the set, and the fight cannot afford that
            # hitch.  Locked for the rest of the scene.
            _perf.plan("m6_train", lambda: self.draw(scratch))
            r = _renderer()
            r.begin()
            if hasattr(r, "add_packed"):
                _w.pack_memo(r, "m6_train_live")
                ok = False
                try:
                    _w.rail_platform(r, 0.0, train=True, snow=1.0,
                                     train_offset=0.0)
                    self._draw_station(r, 0.0)
                    ok = True
                finally:
                    _w.pack_memo_end(ok=ok)
            # Every rig, and every face the scene will switch to: a new
            # (spec, expression) pair builds a GPU template (~3 ms) on the
            # frame it first appears - which is exactly an emotional close-up
            # or the death beat, where a hitch reads worst.
            spot = (PLAYER_POS[0] + 2.0, 0.0, PLAYER_POS[2] + 2.0)
            if hasattr(r, "warm_rigs"):
                r.warm_rigs(_cache["hum"].values(),
                            ("neutral", "sad", "surprised", "worried", "angry"))
            else:
                for hum in _cache["hum"].values():
                    if hum is None:
                        continue
                    keep = getattr(hum, "_expression", "neutral")
                    for expr in ("neutral", "sad", "surprised", "worried", "angry"):
                        hum._expression = expr
                        r.add_humanoid(hum, POSES["stand"], spot, 0.0, rifle_on=True)
                    hum._expression = keep
            r.begin()
        except Exception:
            try:
                _renderer().begin()
            except Exception:
                pass

    def reset(self):
        if self.audio is not None:
            try:
                self.audio.stop()
            except Exception:
                pass
        self.audio = None
        self.started = False
        self.done = False
        self._grab(False)
        self.t = 0.0
        self.firing = False
        self.aiming = False
        self.ads = 0.0
        self.reloading = False
        self.reload_t = 0.0
        self.reload_empty = False
        self.reload_total = RELOAD_EMPTY
        self.reload_mag_in = False
        self.firing_held_during_reload = False
        # Combat clocks are absolute in scene time.  Leaving last_fire at the
        # dead run's timestamp makes every shot after a redeploy "too soon"
        # for the whole next run - the gun simply never fires.
        self.last_fire = -9.0
        self.flash_t = -9.0
        self.hit_mark = -9.0
        self.kick = 0.0
        self.shake = 0.0
        self.hurt = 0.0
        self.yaw = BASE_YAW
        self.pitch = BASE_PITCH
        self.tracers = []
        self.sparks = []
        self.last_hit_head = False
        self.recoil_p = 0.0         # view climb (deg) that recovers when firing stops
        self.recoil_y = 0.0
        self.spread = 0.0           # bloom (deg) over a sustained burst
        self.hit_kind = "hit"       # hit-marker flavour: hit / kill / head
        self.brass = []
        self.decals = []
        self._decal_sig = None      # GL: decals the packed chunk below holds
        self._decal_pack = {}
        self._decal_rows = None
        self._vm_overlay_bounds = None
        self._vm_cover = None
        self._vm_cover_ads = None
        self._vm_cover_reloading = False
        self.impacts = []
        self.dmg_marks = []         # (t, bearing deg) of rounds that hurt
        self.tinks = []             # clock times a casing first hits the deck
        self.spawn_puffs = []
        self._frame = 0
        self._ev = set()
        self._fired_events = set()
        self.guards = []
        self.volkov_delay = 0.0
        self.volkov_pinned = False
        self.volkov_pin_k = 0.0
        self.volkov_flinch_t = -9.0
        self.volkov_threats = 0
        self.overrun = False
        self.kills = 0
        self.dying = False
        self.death_t = 0.0
        self.death_requested = False
        self.death_yaw = BASE_YAW
        self.death_pitch = BASE_PITCH
        self.death_eye0 = None
        self.cleared_t = -9.0
        self.fall_shift = 0.0
        self.volkov_failed = False
        self.fail_t = 0.0
        self.fail_requested = False
        self.fail_pos = None
        self.fail_yaw = BASE_YAW
        self.cine_pending_shot = False
        self.ucilev_fired = False
        self.ucilev_fire_t = -9.0
        self._clear_warned = False
        self._overrun_warned = False
        self._vstate = None
        self._bstate = None
        self._fstate = None
        self.lat = 0.0
        self.crouch = 0.0
        self.lean_roll = 0.0
        self.sway_x = 0.0
        self.sway_y = 0.0
        self.barrel_heat = 0.0
        self._last_hurt_t = -9.0
        self._cover_hint_uses = 0
        self._was_crouched = False
        try:
            from . import yard_hud as _uh
            _uh.reset_hud()
        except Exception:
            pass
        if hasattr(self, "props") and self.props is not None:
            self.props.reset()
        # The subtitle widget is module-owned and driven by THIS scene's clock
        # (int(t * 1000)).  A redeploy rewinds t to 0, so any line left in the
        # widget's history is stamped in the dead run's timebase - a future
        # timestamp the widget would draw with an out-of-range alpha.  A fresh
        # run starts with a clean log.
        try:
            _radio_widget().reset()
        except Exception:
            pass
        # Drop the baked static set + renderer cache so a redeploy cannot
        # inherit a stale/empty cache from the previous (possibly failed) run.
        try:
            _cache["r"] = None
        except Exception:
            pass
        try:
            _w._STATIC_SIG = None
            _w._STATIC_BUILD["active"] = False
            _w._STATIC_BUILD["rebuild"] = False
        except Exception:
            pass

    def active(self):
        return bool(self.started and not self.done)

    def result(self):
        return getattr(STATE, "m6_train_result", None) or ("win" if self.done else None)

    def skip(self):
        return self.force_finish("skip")

    def force_finish(self, result="win"):
        if self.done:
            return False
        if (self.dying or self.volkov_failed
                or getattr(STATE, "player_dead", False)):
            # A failed train run never hands off to the ending film.
            return False
        self.done = True
        self.started = False
        STATE.m6_train_active = False
        STATE.m6_train_result = result
        STATE.m6_train_guards_left = self._living()
        if self.audio is not None:
            try:
                self.audio.stop()
            except Exception:
                pass
        self.firing = False
        self._grab(False)
        try:
            from . import flow as _flow
            _flow.on_train_done(result)
        except Exception:
            pass
        return True

    def set_paused(self, paused):
        if self.audio is not None:
            try:
                self.audio.pause() if paused else self.audio.resume()
            except Exception:
                pass
        if paused:
            self.firing = False
            self.aiming = False
        self._grab(self.active() and not paused and not self.dying and not self.volkov_failed)

    # ── input ──────────────────────────────────────────────────────────
    def handle_event(self, event):
        if not self.active() or self.dying or self.volkov_failed:
            return False
        if event.type == pygame.MOUSEMOTION:
            if self.t >= CONTROL_AT and self.t < CUT_AT:
                dx, dy = event.rel
                sens = 0.11 * (1.0 - 0.38 * self.ads)
                old_y, old_p = self.yaw, self.pitch
                self.yaw = clamp(self.yaw - dx * sens,
                                 BASE_YAW - YAW_LIMIT, BASE_YAW + YAW_LIMIT)
                self.pitch = clamp(self.pitch - dy * sens,
                                   BASE_PITCH - PITCH_LIMIT,
                                   BASE_PITCH + PITCH_LIMIT)
                self.sway_x = clamp(self.sway_x + (self.yaw - old_y) * 0.0038,
                                    -0.028, 0.028)
                self.sway_y = clamp(self.sway_y + (self.pitch - old_p) * 0.0028,
                                    -0.020, 0.020)
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.firing = True
            return True
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.firing = False
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 3:
            self.aiming = True
            return True
        if event.type == pygame.MOUSEBUTTONUP and event.button == 3:
            self.aiming = False
            return True
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_r:
                self._begin_reload()
                return True
            if event.key == pygame.K_TAB:
                from . import yard_hud as U
                U.peek_objective()
                return True
        return False

    def fire_once(self):
        """Test/tool hook: one aimed shot with the current camera."""
        if not self.active() or self.t < CONTROL_AT:
            return False
        self._fire()
        return True

    # ── simulation ─────────────────────────────────────────────────────
    def update(self, keys=None, mouse=None):
        if not self.active():
            return
        dt = clamp(float(getattr(STATE, "dt", 1.0 / 60.0)), 0.0, 0.05)
        if not self.dying and self.t >= CONTROL_AT and self.t < CUT_AT:
            try:
                from mobile import aim_assist as _mob_aa, is_mobile as _is_mob_t3d
                if _is_mob_t3d():
                    _ey, _yw, _pt = self._eye()
                    _fw = _forward(_yw, _pt)
                    _mob_aa.apply_3d_aim_assist(
                        self, dt,
                        enemies=self.guards,
                        camera=(_ey, v_add(_ey, _fw), 68.0 - 15.0 * self.ads),
                        yaw_sign=-1.0, pitch_sign=1.0,
                        yaw_clamp=(BASE_YAW - YAW_LIMIT, BASE_YAW + YAW_LIMIT),
                        pitch_clamp=(BASE_PITCH - PITCH_LIMIT, BASE_PITCH + PITCH_LIMIT),
                    )
            except Exception:
                pass
        if self.dying:
            # The world freezes on the last fight frame while the 3D death
            # camera and body play out.  Only the death clock advances.
            self.death_t += dt
            self.hurt = max(self.hurt, 1.0 - _smooth(0.0, 1.2, self.death_t))
            self.shake = max(self.shake * 0.96, 0.20 * (1.0 - _smooth(0.0, 0.8, self.death_t)))
            if self.death_t >= 2.2 and not self.death_requested:
                self.death_requested = True
                self._grab(False)
                # Hand the frozen frame to the death screen explicitly; the
                # train no longer owns the GAME update once the terminal is up.
                STATE.m6_train_active = False
                STATE.m6_train_death = True
                STATE.request_death_screen = True
            self._prune_fx()
            return
        if self.volkov_failed:
            # Volkov was cut down in the open.  Freeze the fight on that
            # frame, let the last tracers fade, then go to the failure
            # terminal - never to the ending film.
            self.fail_t += dt
            self.shake = max(self.shake * 0.96, 0.25 * (1.0 - _smooth(0.0, 0.9, self.fail_t)))
            self.hurt = max(self.hurt, 0.9 * (1.0 - _smooth(0.0, 1.4, self.fail_t)))
            if self.fail_t > 0.20:
                self.tracers = []
                self.sparks = []
            if self.fail_t >= 1.8 and not self.fail_requested:
                self.fail_requested = True
                self._grab(False)
                STATE.m6_train_active = False
                STATE.m6_train_death = True
                STATE.m6_train_result = "failed"
                STATE.request_death_screen = True
                if self.audio is not None:
                    try:
                        self.audio.stop()
                    except Exception:
                        pass
            return
        self.t += dt
        self._frame += 1
        STATE.m6_train_time = self.t

        # Tactical cover controls: A/D lateral shift behind barricade, C/Ctrl/S crouch
        move_dir = 0.0
        want_crouch = 0.0
        if keys is not None and CONTROL_AT <= self.t < CUT_AT:
            try:
                if keys[pygame.K_a] or keys[pygame.K_LEFT]:
                    move_dir -= 1.0
                if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
                    move_dir += 1.0
                if (keys[pygame.K_c] or keys[pygame.K_LCTRL]
                        or keys[pygame.K_RCTRL] or keys[pygame.K_s]):
                    want_crouch = 1.0
            except Exception:
                pass
        if self.t >= CUT_AT:
            want_crouch = 0.0
            move_dir = 0.0
        if move_dir != 0.0:
            spd = COVER_LAT_SPEED * (0.58 if want_crouch > 0.5 else 1.0)
            self.lat = clamp(self.lat + move_dir * spd * dt,
                             COVER_LAT_MIN, COVER_LAT_MAX)
        c_rate = CROUCH_RATE if want_crouch > self.crouch else CROUCH_RATE * 1.15
        self.crouch = clamp(
            self.crouch + (want_crouch - self.crouch) * min(1.0, dt * c_rate),
            0.0, 1.0)
        if self.crouch > 0.60 and not self._was_crouched:
            self._was_crouched = True
            self._cover_hint_uses += 1
        elif self.crouch < 0.25:
            self._was_crouched = False
        want_roll = (-2.6 * move_dir * self._motion())
        self.lean_roll += (want_roll - self.lean_roll) * min(1.0, dt * 9.0)
        # Damped viewmodel turn-sway recovery + barrel heat cooling
        self.sway_x *= max(0.0, 1.0 - dt * 11.0)
        self.sway_y *= max(0.0, 1.0 - dt * 11.0)
        self.barrel_heat = max(0.0, self.barrel_heat - dt * 0.36)

        self.props.update(self.t, dt, self.audio, shot_at=SHOT_AT)

        # Sight blend: raise fast, lower a touch slower (ADS = RMB).
        want_ads = 1.0 if (self.aiming and not self.reloading
                           and self.crouch < 0.55) else 0.0
        rate = 11.0 if want_ads > self.ads else 7.0
        self.ads = clamp(self.ads + (want_ads - self.ads) * min(1.0, dt * rate),
                         0.0, 1.0)

        if self.t >= CONTROL_AT:
            if mouse is not None:
                mx, my = mouse
                # Deterministic test/tool cursor override.
                sens = 1.0 - 0.22 * self.ads
                want_yaw = BASE_YAW - (mx - WIDTH / 2) / (WIDTH * 0.5) * YAW_LIMIT * sens
                want_pitch = BASE_PITCH + (HEIGHT / 2 - my) / (HEIGHT * 0.5) * PITCH_LIMIT * sens
                self.yaw = clamp(want_yaw, BASE_YAW - YAW_LIMIT, BASE_YAW + YAW_LIMIT)
                self.pitch = clamp(want_pitch, BASE_PITCH - PITCH_LIMIT,
                                   BASE_PITCH + PITCH_LIMIT)
            if self.firing:
                self._fire()

        self.kick = max(0.0, self.kick - dt * 5.5)
        # Recoil recovers once the trigger lets go: fast at first, then easing
        # (a burst climbs, then settles back toward the aim point).
        idle = self.t - self.last_fire
        if idle > 0.06 or self.crouch > 0.60:
            cover_mul = 1.8 if self.crouch > 0.60 else 1.0
            rec = (9.0 * dt + self.recoil_p * 4.0 * dt) * cover_mul
            self.recoil_p = max(0.0, self.recoil_p - rec)
            self.recoil_y -= self.recoil_y * min(1.0, 7.0 * dt * cover_mul)
            self.spread = max(0.0, self.spread - 2.4 * dt * cover_mul)
        self.shake = max(0.0, self.shake - dt * 3.2)
        self.hurt = max(0.0, self.hurt - dt)
        self._update_reload(dt)

        self._spawn_guards()
        self._update_guards(dt)
        self._update_suppression(dt)

        if self.t >= SHOT_AT and "shot" not in self._ev:
            self._ev.add("shot")
            self._volkov_shot()
        if (self.cine_pending_shot and not self.ucilev_fired
                and self.t >= HIT_AT):
            self._ucilev_fire()
        # The shot's aftermath: silence drop into wind + tinnitus, distant report,
        # snow footsteps, cloth catch, body thud, cold breaths, doors, bolt, K9 rack.
        for ev, at, call in (("tinnitus", HIT_AT + 0.12, "tinnitus"),
                             ("report", HIT_AT + 0.75, "report"),
                             ("cloth", HIT_AT + 1.25, "cloth"),
                             ("thud", DOWN_AT + SLOW_LAG - 0.05, "thud"),
                             ("bolt", SHOT_AT + CINE_SHOT3_END + 0.08 + SLOW_LAG, "bolt_cycle"),
                             ("rack", SHOT_AT + CINE_SHOT5_END + 0.85 + SLOW_LAG, "rifle_rack")):
            if (self.ucilev_fired and self.t >= at and ev not in self._ev):
                self._ev.add(ev)
                if self.audio:
                    getattr(self.audio, call)()
        if (self.ucilev_fired and self.t >= SHOT_AT + 2.55
                and "biri_step" not in self._ev):
            self._ev.add("biri_step")
            if self.audio:
                self.audio.step("snow", 0.34)
        # The squad is heard before it is seen: the truck in the yard, its
        # tailgate, and every station door as a Guard pushes it open.
        if self.t < SHOT_AT:
            for ev, at, call in (("truck", TRUCK_START_T + 0.05, "truck_arrive"),
                                 ("tailgate", TRUCK_GATE_T[0], "tailgate")):
                if self.t >= at and ev not in self._ev:
                    self._ev.add(ev)
                    if self.audio:
                        getattr(self.audio, call)()
            for g in self.guards:
                plan = g.get("entry")
                if (plan and plan["src"] != "truck" and g.get("entering")
                        and ("door", g["slot"]) not in self._ev):
                    self._ev.add(("door", g["slot"]))
                    if self.audio:
                        self.audio.door_creak()
        if self.t >= DOORS_AT + SLOW_LAG and "doors" not in self._ev:
            self._ev.add("doors")
            if self.audio:
                self.audio.doors()
            try:
                audio.play_music("assets/music/ost/08_i_chose_the_many.mp3",
                                 volume=0.38, fade_ms=2600)
            except Exception:
                pass
        if self.t >= DEPART_AT + SLOW_LAG and "depart" not in self._ev:
            self._ev.add("depart")
            if self.audio:
                self.audio.restore_depart_bed()
                self.audio.depart()
        if self.t >= HIT_AT + 2.25 + SLOW_LAG and "breath" not in self._ev:
            self._ev.add("breath")
            if self.audio:
                self.audio.breath()
        self._update_guard_fire(dt)
        self._prune_fx()
        if self.t >= DURATION:
            self.force_finish("win")

    def _prune_fx(self):
        now = self.t
        self.tracers = [x for x in self.tracers if now - x[0] < 0.12]
        self.sparks = [x for x in self.sparks if now - x[0] < 0.5]
        self.impacts = [x for x in self.impacts if now - x[0] < 0.55]
        self.brass = [b for b in self.brass if now - b[0] < 7.0]
        if self.tinks:
            due = [x for x in self.tinks if x <= now]
            if due:
                self.tinks = [x for x in self.tinks if x > now]
                if self.audio:
                    self.audio.tink()
        self.dmg_marks = [m for m in self.dmg_marks if now - m[0] < 0.85]
        self.spawn_puffs = [x for x in self.spawn_puffs if now - x[0] < 0.6]

    def _living(self, posted=False):
        """Living Guards; ``posted`` leaves out the ones still walking on
        (they cannot pin Volkov from a doorway or a truck bed)."""
        return sum(1 for g in self.guards
                   if g.get("active") and g.get("alive")
                   and not (posted and g.get("entering")))

    def _spawn_guards(self):
        now = self.t
        living = self._living()
        for g in self.guards:
            if g.get("active"):
                continue
            spawn = float(g.get("spawn", 99.0))
            plan = g.get("entry")
            # A walk-on starts early enough to reach cover at ``spawn``;
            # a test that pushes ``spawn`` out disarms the walk-on too.
            start = spawn if not plan else (
                plan["t0"] + max(0.0, spawn - plan["arrive"]))
            if now < start:
                continue
            # Reserves are the answer to a clean sweep: if the player has the
            # platform under control, the Guard commits its last two bodies so
            # the final run still has a fight.
            if g.get("reserve") and (living > 1 or now > RESERVE_CUTOFF):
                continue
            if not g.get("reserve") and living >= MAX_LIVING:
                continue
            prof = _guard_profile(g.get("kind"))
            g["active"] = True
            g["alive"] = True
            g["hp"] = prof["hp"]
            g["max_hp"] = prof["hp"]
            g["spawn_t"] = now
            g["flinch"] = 0.0
            g["wp"] = 0
            g["next_fire"] = 0
            g["burst_left"] = 0
            living += 1
            if plan:
                g["entering"] = True
                g["entry_t0"] = now
                g["pos"] = plan["bed"]
                # the crouch-to-cover blend plays when he arrives
                g["spawn_t"] = 1e9
            else:
                self.spawn_puffs.append((now, g["pos"]))

    def _step_entry(self, g):
        plan = g["entry"]
        el = self.t - g.get("entry_t0", plan["t0"])
        pos, moving, done = _entry_at(plan, el)
        g["pos"] = pos
        g["moving"] = moving
        # Hidden in the doorway until the leaf has swung far enough to show
        # him; on the truck he is visible from the moment he stands up.
        g["hidden"] = plan["src"] != "truck" and el < plan["pre"] * 0.55
        if done:
            g["entering"] = False
            g["hidden"] = False
            g["moving"] = False
            g["spawn_t"] = self.t

    def _update_guards(self, dt):
        for g in self.guards:
            g["flinch"] = max(0.0, float(g.get("flinch", 0.0)) - dt)
            if not (g.get("active") and g.get("alive")):
                continue
            if g.get("entering"):
                self._step_entry(g)
                continue
            prof = _guard_profile(g.get("kind"))
            path = g.get("path") or ()
            wp = int(g.get("wp", 0))
            moving = False
            if wp < len(path):
                when, tx, tz = path[wp]
                if self.t >= when:
                    px, py, pz = g["pos"]
                    dx, dz = tx - px, tz - pz
                    dist = math.hypot(dx, dz)
                    speed = float(prof.get("speed", 0.0))
                    if dist > 0.06 and speed > 0.0:
                        step = min(dist, speed * dt)
                        px += dx / dist * step
                        pz += dz / dist * step
                        g["pos"] = (px, py, pz)
                        g["yaw"] = _w.yaw_to((px, 0.0, pz), (tx, 0.0, tz))
                        moving = True
                    else:
                        g["pos"] = (tx, py, tz)
                        g["wp"] = wp + 1
            g["moving"] = moving
            if not moving:
                eye = self._eye()[0]
                g["yaw"] = _w.yaw_to((g["pos"][0], 0.0, g["pos"][2]),
                                     (eye[0], 0.0, eye[2]))

    def _cover_blocks(self, src, dst):
        """True when one of the platform crates stands between two points."""
        dx, dy, dz = dst[0] - src[0], dst[1] - src[1], dst[2] - src[2]
        dist = math.sqrt(dx * dx + dy * dy + dz * dz)
        if dist <= 1e-6:
            return False
        d = (dx / dist, dy / dist, dz / dist)
        for cx, cz, hw, hd, top in _CRATES:
            block = _ray_aabb(src, d, (cx - hw, _SLOT_GROUND, cz - hd),
                              (cx + hw, top, cz + hd))
            if block is not None and block < dist - 0.18:
                return True
        return False

    def _update_guard_fire(self, dt):
        if self.t >= SHOT_AT:
            return
        for g in self.guards:
            if not (g.get("active") and g.get("alive")) or g.get("entering"):
                continue
            prof = _guard_profile(g.get("kind"))
            fire = g.get("fire")
            if fire is None:
                slot = int(g.get("slot", -1))
                spec = _GUARD_SLOTS[slot] if 0 <= slot < len(_GUARD_SLOTS) else {}
                fire = spec.get("fire", ())
            nf = int(g.get("next_fire", 0))
            if nf < len(fire) and self.t >= fire[nf]:
                g["next_fire"] = nf + 1
                g["burst_left"] = int(prof["burst"])
                g["burst_damage"] = int(prof["damage"])
                g["burst_next"] = self.t
            if int(g.get("burst_left", 0)) > 0 and self.t >= g.get("burst_next", 0.0):
                self._guard_shot(g, prof)

    def _guard_shot(self, g, prof):
        if self.done or getattr(STATE, "player_dead", False):
            return
        src = (g["pos"][0], g["pos"][1] + 1.38, g["pos"][2])
        eye, _yaw, _pitch = self._eye()
        kind = g.get("kind", "rifle")
        # Designated Guards visibly suppress Volkov's cover lane when pinned
        # (Marksmen always threaten Biribel to force snap-aim or ducking).
        suppress_volkov = (
            self.t >= CONTROL_AT + 1.5
            and kind != "marksman"
            and (self.volkov_pinned and g["slot"] % 2 == 1
                 or (not self.volkov_pinned and g["slot"] % 4 == 0))
        )
        if suppress_volkov:
            vpos, _vm, _vp = _volkov_at(self.t, self.volkov_delay)
            j1 = (_drip(self.t * 37.0, g["slot"]) - 0.5) * 1.15
            j2 = (_drip(self.t * 53.0, g["slot"] + 3) - 0.5) * 0.70
            dst = (vpos[0] + j1, vpos[1] + 1.18 + abs(j2) * 0.35,
                   max(3.3, vpos[2] - 0.65 + j2 * 0.4))
        else:
            # Fire at the head and shoulders: cover is respected.
            dst = (eye[0] + math.sin(self.t * 8.3 + g["slot"] * 1.7) * 0.75,
                   eye[1] - 0.18,
                   eye[2] + math.cos(self.t * 6.1 + g["slot"] * 2.3) * 0.75)
            if self._cover_blocks(src, dst):
                g["burst_next"] = self.t + 0.30
                return
        g["burst_left"] = max(0, int(g.get("burst_left", 0)) - 1)
        g["last_shot_t"] = self.t
        gap = float(prof.get("gap", 0.1))
        g["burst_next"] = self.t + (gap if g["burst_left"] else 0.45)
        if self.audio:
            if kind == "heavy":
                self.audio.heavy_shot()
            elif kind == "marksman":
                self.audio.marksman_crack()
            else:
                self.audio.guard_shot()
            if not suppress_volkov and _drip(self.t * 60.0, g["slot"]) < 0.45:
                self.audio.whiz()
        col = ((255, 202, 136) if kind == "heavy" else
               (196, 232, 255) if kind == "marksman" else (255, 214, 156))
        if suppress_volkov:
            self.tracers.append((self.t, src, dst, col))
            self.props.add_volkov_impact(
                self.t, dst, int(self.t * 97 + g["slot"] * 13) & 0xFFF)
            self.volkov_flinch_t = self.t
            return
        # Tucked behind the sandbag/crate barricade: rounds smash into cover!
        if self.crouch > 0.60:
            fwd_base = _forward(BASE_YAW, 0.0)
            rgt_base = _right(BASE_YAW)
            crgt = (-rgt_base[0], 0.0, -rgt_base[2])
            jit = (_drip(self.t * 71.0, g["slot"]) - 0.5) * 0.70
            imp = (
                eye[0] + fwd_base[0] * 1.42 + crgt[0] * jit,
                _tc.COVER_TOP_Y - 0.04 + (_drip(self.t * 43.0, g["slot"]) - 0.5) * 0.14,
                eye[2] + fwd_base[2] * 1.42 + crgt[2] * jit,
            )
            self.tracers.append((self.t, src, imp, col))
            self.props.add_cover_hit(
                self.t, imp, int(self.t * 113 + g["slot"] * 17) & 0xFFF)
            if self.audio:
                self.audio.cover_hit()
            self.shake = max(self.shake, 0.14)
            return
        self.tracers.append((self.t, src, dst, col))
        p = STATE.player
        if p is not None:
            damage = int(g.get("burst_damage", _GUARD_DAMAGE))
            p.hp = max(PLAYER_HP_FLOOR, p.hp - damage)
            self.hurt = max(self.hurt, 0.20 + damage * 0.022)
            self._last_hurt_t = self.t
            _e, yaw_v, _pv = self._eye()
            bearing = (_w.yaw_to(eye, g["pos"]) - yaw_v + 180.0) % 360.0 - 180.0
            self.dmg_marks.append((self.t, bearing))
            self.shake = max(self.shake, 0.35 + damage * 0.035)
            if p.hp <= 0:
                self._player_down()

    def _player_down(self):
        """Biribel is hit for the last time - play the death in 3D.

        The scene stays active and freezes the fight while a third-person
        camera follows the body down.  After the beat, the normal death screen
        takes over (it still draws this frozen 3D frame behind its terminal)
        and its restart button respawns at the train checkpoint.
        """
        if self.done or self.dying:
            return
        p = STATE.player
        if p is not None:
            p.hp = 0
        STATE.player_dead = True
        STATE.m6_train_result = "dead"
        STATE.m6_train_guards_left = self._living()
        STATE.m6_train_death = False
        eye0, yaw0, pitch0 = self._eye()
        self.death_eye0 = eye0
        self.dying = True
        self.death_t = 0.0
        self.death_requested = False
        self.death_yaw = yaw0
        self.death_pitch = pitch0
        self.firing = False
        self.reloading = False
        self.hurt = 1.0
        self.shake = 1.0
        if self.audio is not None:
            try:
                self.audio.stop()
            except Exception:
                pass

    def _update_suppression(self, dt):
        if self.t < CONTROL_AT or self.t >= SHOT_AT:
            self.volkov_pinned = False
            self.volkov_threats = 0
            self.volkov_pin_k = max(0.0, self.volkov_pin_k - dt * 6.0)
            return
        living = self._living(posted=True)
        self.volkov_threats = living
        self.volkov_pinned = living >= VOLKOV_PIN_THREAT
        if self.volkov_pinned:
            self.volkov_delay = min(VOLKOV_DELAY_MAX,
                                    self.volkov_delay + dt * VOLKOV_DELAY_RATE)
        want_pin = 1.0 if (self.volkov_pinned and self.t < SHOT_AT - 0.6) else 0.0
        pin_rate = 7.5 if want_pin > self.volkov_pin_k else 4.2
        self.volkov_pin_k = clamp(
            self.volkov_pin_k + (want_pin - self.volkov_pin_k) * min(1.0, dt * pin_rate),
            0.0, 1.0,
        )
        if (living == 0 and self.t > CONTROL_AT and self.cleared_t < 0.0
                and any(g.get("active") for g in self.guards)):
            self.cleared_t = self.t

    @property
    def wounded(self):
        p = STATE.player
        return bool(p is not None and getattr(p, "hp", 999) <= 35)

    def _eye(self):
        sway = 1.65 if self.wounded else 1.0
        yaw = (self.yaw + self.recoil_y
               + 0.35 * math.sin(self.t * 1.3) * self._motion() * sway)
        pitch = (self.pitch + self.recoil_p + self.kick * (0.9 - 0.32 * self.ads)
                 + 0.2 * math.sin(self.t * 1.7) * self._motion() * sway)
        rgt = _right(BASE_YAW)
        crgt = (-rgt[0], 0.0, -rgt[2])     # renderer screen-right
        eye_y = PLAYER_POS[1] + PLAYER_EYE - CROUCH_DROP * self.crouch
        eye = (PLAYER_POS[0] + crgt[0] * self.lat,
               eye_y,
               PLAYER_POS[2] + crgt[2] * self.lat)
        shk_scale = 1.0
        try:
            from core.user_settings import SETTINGS
            shk_scale = clamp(float(getattr(SETTINGS, "shake_scale", 100)) / 100.0,
                              0.0, 1.5)
        except Exception:
            pass
        shk = self.shake * 0.05 * shk_scale
        if shk:
            eye = (eye[0] + math.sin(self.t * 61.0) * shk,
                   eye[1] + math.sin(self.t * 47.0 + 2.0) * shk,
                   eye[2])
        return eye, yaw, pitch

    def _reduced_motion(self):
        return bool(getattr(STATE, "reduced_motion", False))

    def _motion(self):
        return 0.0 if self._reduced_motion() else 1.0

    def _flash_scale(self):
        try:
            from core.user_settings import SETTINGS
            if getattr(SETTINGS, "flash_reduction", False):
                return 0.35
        except Exception:
            pass
        return 1.0

    def _begin_reload(self):
        if self.reloading:
            return
        if getattr(STATE, "k9_ammo_in_mag", 0) >= getattr(STATE, "k9_mag_size", 30):
            return
        if getattr(STATE, "k9_spare_mags", 0) <= 0:
            if self.audio:
                self.audio.dry()
            return
        self.reload_empty = getattr(STATE, "k9_ammo_in_mag", 0) <= 0
        self.reload_total = RELOAD_EMPTY if self.reload_empty else RELOAD_TACTICAL
        if self.wounded:
            self.reload_total *= 1.18
        self.reload_t = self.reload_total
        self.reload_mag_in = False
        self.reloading = True
        self.aiming = False
        self.firing_held_during_reload = self.firing
        if self.audio:
            self.audio.reload()

    def begin_reload(self):
        return self._begin_reload()

    def beginreload(self):
        return self._begin_reload()

    def _update_reload(self, dt):
        if not self.reloading:
            return
        self.reload_t -= dt
        p = self.reload_progress()
        if not self.reload_mag_in and p >= RMAG_IN:
            self.reload_mag_in = True
            if getattr(STATE, "k9_spare_mags", 0) > 0:
                STATE.k9_spare_mags -= 1
                # The K9 counter is magazine capacity, not capacity + chamber:
                # a tactical reload refills to mag_size and the HUD stays 24/24.
                STATE.k9_ammo_in_mag = getattr(STATE, "k9_mag_size", 30)
        if self.reload_t <= 0:
            self.reloading = False

    def reload_progress(self):
        if not self.reloading:
            return 1.0
        return 1.0 - clamp(self.reload_t / self.reload_total, 0.0, 1.0)

    def reloadprogress(self):
        return self.reload_progress()

    def update_reload(self, dt):
        return self._update_reload(dt)

    def updatereload(self, dt):
        return self._update_reload(dt)

    def _fire(self):
        if self.dying or self.reloading or self.t < CONTROL_AT or self.crouch > 0.65:
            return
        now = self.t
        if now - self.last_fire < FIRE_INTERVAL:
            return
        if getattr(STATE, "k9_ammo_in_mag", 0) <= 0:
            if now - self.last_fire > 0.25:
                self.last_fire = now
                if self.audio:
                    self.audio.dry()
                self._begin_reload()
            return
        self.last_fire = now
        STATE.k9_ammo_in_mag -= 1
        STATE.shots_fired = getattr(STATE, "shots_fired", 0) + 1
        self.flash_t = now
        self.barrel_heat = min(1.0, self.barrel_heat + 0.11)
        if self.audio:
            self.audio.shot()

        seq = int(getattr(STATE, "shots_fired", 0))
        ads_k = 1.0 - 0.45 * self.ads
        # The round leaves along the aim the player held, not the one the
        # muzzle climbs to a frame later: kick after the ray is cast.
        eye, aim_yaw, aim_pitch = self._eye()
        self.kick = 1.0 - 0.25 * self.ads
        # Bloom over a burst, tighter down the sights; deterministic per round.
        sp = self.spread * (0.35 if self.ads > 0.5 else 1.0)
        fwd = _forward(aim_yaw + (_drip(seq, 5) - 0.5) * 2.0 * sp,
                       aim_pitch + (_drip(seq, 6) - 0.5) * 2.0 * sp)
        # This round kicks the NEXT one: the muzzle climbs and zigs.
        self.recoil_p = min(5.0, self.recoil_p + 0.55 * ads_k)
        self.recoil_y += (_drip(seq, 7) - 0.5) * 0.36 * ads_k
        self.spread = min(0.9, self.spread + 0.15)
        self._eject_brass(now, eye, aim_yaw, seq)

        def _apply_blast_damage(g, dmg, hit_dir, explosive=False):
            g["hp"] -= dmg
            g["hit_t"] = now
            g["hit_dir"] = hit_dir
            g["flinch"] = 0.42
            g["burst_next"] = max(g.get("burst_next", 0.0), now + 0.45)
            if g["hp"] <= 0 and g.get("alive"):
                g["alive"] = False
                g["dead_t"] = now
                g["dead_land"] = None
                g["burst_left"] = 0
                g["moving"] = False
                g["track"] = 1 if explosive else 0
                g["dead_yaw"] = _w.yaw_to((g["pos"][0], 0.0, g["pos"][2]),
                                          (eye[0], 0.0, eye[2]))
                self.hit_mark = now
                self.hit_kind = "kill"
                self.kills += 1
                STATE.hostiles_killed = getattr(STATE, "hostiles_killed", 0) + 1
                if self._living() == 0:
                    self.cleared_t = now

        hit = self._hitscan(eye, fwd)
        world = _world_hit(eye, fwd)
        prop_max = min(hit[1] if hit is not None else 90.0,
                       world[0] if world is not None else 90.0)
        prop_hit = self.props.try_hit(
            now, eye, fwd, prop_max, self.guards, self.audio,
            TRUCK_X, _truck_z(now), TRUCK_HALF_L, _apply_blast_damage)
        muzzle = self._muzzle_world()
        if prop_hit is not None:
            _pd, end, pkind = prop_hit
            STATE.shots_hit = getattr(STATE, "shots_hit", 0) + 1
            self.hit_mark = now
            if pkind == "drum":
                self.hit_kind = "kill"
                self.shake = max(self.shake, 0.85)
            else:
                self.hit_kind = "hit"
        elif hit is not None and (world is None or hit[1] <= world[0] + 0.05):
            g, t_hit = hit
            head = bool(self.last_hit_head)
            point = (eye[0] + fwd[0] * t_hit, eye[1] + fwd[1] * t_hit,
                     eye[2] + fwd[2] * t_hit)
            self.sparks.append((now, point, (176, 44, 44)))
            self.impacts.append((now, point, "flesh", (-fwd[0], -fwd[1], -fwd[2])))
            # Spatter on whatever stands behind him.
            behind = _world_hit((point[0] + fwd[0] * 0.4, point[1] + fwd[1] * 0.4,
                                 point[2] + fwd[2] * 0.4), fwd, tmax=7.0)
            if behind is not None:
                bp = tuple(point[i] + fwd[i] * (0.4 + behind[0]) for i in range(3))
                self._add_decal(bp, behind[2], "flesh", 0.07 + 0.05 * _drip(seq, 9))
            self.hit_mark = now
            self.hit_kind = "head" if head else "hit"
            g["hp"] -= HIT_DAMAGE * (2.5 if head else 1.0)
            g["hit_t"] = now
            fn = math.hypot(fwd[0], fwd[2]) or 1.0
            g["hit_dir"] = (fwd[0] / fn, fwd[2] / fn)
            g["flinch"] = 0.24 * float(_guard_profile(g.get("kind")).get("flinch", 1.0))
            # Suppressing fire knocks a Guard off rhythm and protects Volkov
            g["burst_next"] = max(g.get("burst_next", 0.0), now + 0.22)
            STATE.shots_hit = getattr(STATE, "shots_hit", 0) + 1
            if self.audio:
                self.audio.impact(True)
                if head:
                    self.audio.headshot()
            if g["hp"] <= 0:
                g["alive"] = False
                g["dead_t"] = now
                g["dead_land"] = None
                g["burst_left"] = 0
                g["moving"] = False
                g["track"] = 1 if head else (0 if _drip(g.get("slot", 0), seq) < 0.55 else 2)
                g["dead_yaw"] = _w.yaw_to((g["pos"][0], 0.0, g["pos"][2]),
                                          (eye[0], 0.0, eye[2]))
                self.hit_kind = "head" if head else "kill"
                self.kills += 1
                STATE.hostiles_killed = getattr(STATE, "hostiles_killed", 0) + 1
                if self._living() == 0:
                    self.cleared_t = now
            end = point
        elif world is not None:
            tw, kind, n = world
            end = (eye[0] + fwd[0] * tw, eye[1] + fwd[1] * tw, eye[2] + fwd[2] * tw)
            self.impacts.append((now, end, kind, n))
            self._add_decal(end, n, kind)
            if self.audio:
                self.audio.impact(False)
        else:
            end = (eye[0] + fwd[0] * 90.0, eye[1] + fwd[1] * 90.0,
                   eye[2] + fwd[2] * 90.0)
        self.tracers.append((now, muzzle, end, (255, 226, 170)))

    def _add_decal(self, pos, n, kind, size=0.05):
        self.decals.append((pos, n, kind, size))
        if len(self.decals) > _DECAL_CAP:
            del self.decals[0]

    def _eject_brass(self, now, eye, aim_yaw, seq):
        """Throw a casing out of the ejection port: right, up and a little back."""
        rgt = _right(aim_yaw)
        fw = _forward(aim_yaw, 0.0)
        o = (eye[0] + rgt[0] * 0.20 + fw[0] * 0.50,
             eye[1] - 0.13,
             eye[2] + rgt[2] * 0.20 + fw[2] * 0.50)
        h1, h2, h3 = _drip(seq, 11), _drip(seq, 12), _drip(seq, 13)
        v = (rgt[0] * (1.5 + 0.7 * h1) - fw[0] * 0.3,
             1.5 + 0.7 * h2,
             rgt[2] * (1.5 + 0.7 * h1) - fw[2] * 0.3 + (h3 - 0.5) * 0.4)
        self.brass.append((now, o, v, seq))
        a1 = (v[1] + math.sqrt(max(0.0, v[1] * v[1] + 19.6 * (o[1] - _SLOT_GROUND - 0.012)))) / 9.8
        self.tinks.append(now + a1)
        if len(self.brass) > _BRASS_CAP:
            del self.brass[0]

    def _hitscan(self, eye, fwd):
        best = None
        zone = 0
        for g in self.guards:
            if not (g.get("active") and g.get("alive")) or g.get("hidden"):
                continue
            base = g["pos"]
            big = g.get("kind") == "heavy"
            radii = ((1.30, 0.42), (1.56, 0.36)) if big else ((1.32, 0.38), (1.60, 0.32))
            for zi, (dy, rad) in enumerate(radii):
                hit = _ray_sphere(eye, fwd, (base[0], base[1] + dy, base[2]), rad)
                if hit is not None and hit < 45.0 and (best is None or hit < best[1]):
                    best = (g, hit)
                    zone = zi
        if best is None:
            return None
        # The two spheres overlap: call it a headshot when the round arrives
        # nearer the head's centre than the chest's, not by which sphere it
        # entered first.
        gb = best[0]["pos"]
        big = best[0].get("kind") == "heavy"
        py = eye[1] + fwd[1] * best[1] - gb[1]
        self.last_hit_head = abs(py - (1.56 if big else 1.60)) < abs(py - (1.30 if big else 1.32))             and py > 1.42
        for cx, cz, hw, hd, top in _CRATES:
            lo = (cx - hw, _SLOT_GROUND, cz - hd)
            hi = (cx + hw, top, cz + hd)
            block = _ray_aabb(eye, fwd, lo, hi)
            if block is not None and block < best[1]:
                return None
        return best

    def _volkov_shot(self):
        threats = [g for g in self.guards
                   if g.get("active") and g.get("alive")]
        STATE.m6_train_guards_left = len(threats)
        if len(threats) >= 2:
            # The lane was never cleared.  Volkov does not reach the train;
            # the squad cuts him down in the open and the run is a failure.
            self.overrun = True
            self.volkov_failed = True
            self.fail_t = 0.0
            self.fail_requested = False
            STATE.m6_train_overrun = True
            STATE.m6_train_result = "failed"
            STATE.m6_volkov_dead = True
            fail_pos, _mode, _phase = _volkov_at(SHOT_AT, self.volkov_delay)
            self.fail_pos = tuple(fail_pos)
            threats.sort(key=lambda g: _dist2(g["pos"], fail_pos))
            self.fail_yaw = _w.yaw_to(fail_pos, threats[0]["pos"])
            for i, g in enumerate(threats[:3]):
                src = (g["pos"][0], g["pos"][1] + 1.38, g["pos"][2])
                dst = (fail_pos[0] + 0.10 * (i - 1),
                       fail_pos[1] + 1.00,
                       fail_pos[2] + 0.06 * (i - 1))
                self.tracers.append((self.t, src, dst, (255, 198, 138)))
            if self.audio:
                self.audio.guard_shot()
                self.audio.guard_shot()
            self.shake = max(self.shake, 1.0)
            return
        # The lane is clear enough.  Ucilev's shot from the signal tower is
        # the one thing the player cannot take off the board.  Volkov dies
        # at the train; the mission continues to the ending film.
        self.overrun = False
        STATE.m6_train_overrun = False
        self.shake = max(self.shake, 0.45)
        self.cine_pending_shot = True
        self.ucilev_fired = False
        fall_pos, _mode, _phase = _volkov_at(DOWN_AT, self.volkov_delay)
        self.fall_shift = clamp(fall_pos[2] - 0.55, 0.0, 1.8)

    def _ucilev_fire(self):
        self.ucilev_fired = True
        self.ucilev_fire_t = self.t
        STATE.m6_volkov_dead = True
        if self.audio:
            self.audio.sniper_crack()
            self.audio.duck_for_shot()
        try:
            audio.fade_out_music(180)
        except Exception:
            pass
        self.shake = max(self.shake, 1.0)
        vpos, _mode, _phase = _volkov_at(HIT_AT, self.volkov_delay)
        src = (TOWER_KNEE[0], TOWER_KNEE[1] + 0.24, TOWER_KNEE[2])
        dst = (vpos[0], vpos[1] + 1.05, vpos[2])
        self.tracers.append((self.t, src, dst, (236, 242, 255)))
        self.sparks.append((self.t, (vpos[0], vpos[1] + 1.05, vpos[2]),
                            (130, 26, 30)))

    def _dynamic_pools(self, r, t):
        """GL floor pools for the spills that move (A5).

        The sprite versions stay on the software backend (painter order is
        fine there); on GL a screen-facing glow at ground height painted up
        the carriage side, which is the oval in the playtest screenshot.
        """
        if getattr(r, "backend", "") != "gl" or self.dying:
            return ()
        out = []
        G = _SLOT_GROUND
        # carriage window spill: follows the departing train
        tx = self._train_offset(t)
        for x in (6.0, 11.0, 16.0):
            out.append({"pos": (tx + x, 0.08, -2.45), "range": 2.6,
                        "color": P.SODIUM, "hot": _POOL_HOT,
                        "intensity": 0.48})
        # guard doors: hallway light on the slab while a leaf is open
        for door, dx in DOOR_X.items():
            k = _door_open(self.guards, door, t)
            if k > 0.02:
                out.append({"pos": (dx, G + 0.06, 8.1), "range": 2.4,
                            "color": P.SODIUM, "hot": _POOL_HOT,
                            "intensity": 0.60 * k})
        # truck: moving beams, then the parked work lamp
        z = _truck_z(t)
        hz = z - TRUCK_HALF_L
        lamp = _smooth(TRUCK_STOP_T - 0.1, TRUCK_STOP_T + 0.15, t)
        if lamp > 0.0:
            out.append({"pos": (TRUCK_X - 0.4, 0.10, hz - 1.3), "range": 3.2,
                        "color": P.SODIUM, "hot": _POOL_HOT,
                        "intensity": 0.50 * lamp})
        if TRUCK_START_T <= t < TRUCK_STOP_T and len(self.props.broken_headlights) < 2:
            out.append({"pos": (TRUCK_X, 0.10, z + TRUCK_HALF_L + 4.0),
                        "range": 3.4, "color": P.LAMP_WHITE,
                        "hot": (255, 238, 190), "intensity": 0.38})
        out.extend(self.props.extra_pools(
            t, TOWER_EYE, is_gl=True,
            reduced_motion=bool(getattr(STATE, "reduced_motion", False))))
        # torch guards after the departure sweep the ballast
        if t >= DEPART_AT and not self.volkov_failed:
            for i in range(len(_TORCH_GUARDS)):
                if t < DEPART_AT + _TORCH_GUARDS[i][2]:
                    continue
                _pose, pos, _yaw, walking, (fx, fz) = _torch_guard_state(i, t)
                sweep = 0.0 if walking else 0.45 * math.sin(
                    (t - DEPART_AT) * 1.3 + i)
                cs, sn = math.cos(sweep), math.sin(sweep)
                dx, dz = fx * cs - fz * sn, fx * sn + fz * cs
                out.append({"pos": (pos[0] + dx * 3.2, 0.10, pos[2] + dz * 3.2),
                            "range": 2.8, "color": (206, 222, 255),
                            "hot": (232, 240, 255), "intensity": 0.55})
        return out

    # ── draw ───────────────────────────────────────────────────────────
    def draw(self, surface):
        if not self.active():
            return False
        self._snapshot_for_blend(surface)
        r = _renderer()
        t = self.t
        if t > HIT_AT and not self.volkov_failed and not self.dying:
            t = _anim_t(t)
        # Solve the death once: the camera, both actors and the death FX used
        # to re-run the same pose/IK 3-4 times a frame and could drift apart.
        self._vstate = None
        self._bstate = None
        self._fstate = None
        if self.volkov_failed:
            if self.fail_pos is not None:
                self._fstate = _volkov_fail_state(
                    self.fail_t, t, self.fail_pos, self.fail_yaw,
                    self.volkov_delay)
        elif t >= HIT_AT:
            self._vstate = _volkov_death_state(t, self.volkov_delay)
            if t - SHOT_AT >= BIRI_RUN_AT:
                self._bstate = _biribel_catch_state(t, self._vstate)
        eye, yaw, pitch = self._eye()
        live_eye = None if self.dying else eye
        live_fwd = None if self.dying else _forward(yaw, pitch)
        flashes = self._flash_lights(t)
        if t < CUT_AT and not self.dying:
            flashes = tuple(self.props.extra_lights(
                t, self._flash_scale(), tower_eye=TOWER_EYE,
                reduced_motion=self._reduced_motion(),
            )) + flashes
        _light(r, live_eye if t < CUT_AT else None,
               live_fwd if t < CUT_AT else None, t=t,
               flashes=flashes,
               pools=self._dynamic_pools(r, t),
               broken_lamps=self.props.broken_lamps,
               failed=self.volkov_failed)
        self._draw_camera(r, t)
        _sky(r, t * 1000.0)
        r.begin()
        _look.scene(r, "m6_train")
        use_gl = getattr(r, "backend", "") == "gl"
        if use_gl and t < CUT_AT and _perf.detail() >= 0.70:
            r.set_sun_shadow((0.40, -0.72, 0.38), (3.5, 0.6, 3.5), 26.0,
                             k=0.48, col=(0.07, 0.10, 0.22))
        r.volumetrics = 0.72
        r.snow_accum = 0.48
        r.lens_frost = 0.48
        r.dof_strength = 0.30 * float(getattr(self, "ads", 0.0))
        r.ground_bounce = (0.50, 0.56, 0.68)
        r.fog_scatter = ((0.35, 0.28, 0.88), (42, 34, 28))
        del _w.LAST[:]          # probe reads only this frame's actors
        # The platform, station shell and dressing never move before the
        # catch cut, so bake them once: the old per-frame Python packing was
        # most of the frame budget, and the fight needs that budget for the
        # eight-actor roster.
        static = t < CUT_AT
        normal_light = r.light
        rebuild = True
        bake_ok = False
        if static:
            # Bake the shell with a little more ambient than the live action
            # light: the point-light pools are baked out of the static pass
            # (they are replaced by floor sprites), so the wall/platform need
            # the lift to match the actors.  Kept close to the action rig -
            # a brighter, warmer bake used to leave the set reading warmer
            # than the people standing in it.
            from engine3d import Light as _Light
            r.light = _Light(direction=(-0.42, 0.70, -0.40), ambient=0.25,
                             diffuse=0.66, sky=0.18, tint=(0.84, 0.90, 1.06))
            rebuild = _w.static_scene(r, "m6_train_static")
        try:
            if rebuild or not static:
                if not static:
                    # After the cut the set is drawn live (the cinematic rigs
                    # light it).  Its geometry never changes, so after the
                    # first live frame the packed chunk is replayed verbatim;
                    # only the animated sprites, the departing carriage and
                    # the yard wires need a per-frame pass.
                    if _w.pack_memo_ready(r, "m6_train_live"):
                        tx = self._train_offset(t)
                        _w.pack_memo_replay(r)
                        _w.train_body(r, tx)
                        self._draw_yard_wires(r)
                        self._draw_static_lights(r, t, train_offset=tx,
                                                 snow_n=120, beacon=True)
                    else:
                        _w.pack_memo(r, "m6_train_live")
                        ok = False
                        try:
                            _w.rail_platform(r, t * 1000.0, train=True, snow=1.0,
                                             train_offset=self._train_offset(t))
                            self._draw_station(r, t)
                            ok = True
                        finally:
                            _w.pack_memo_end(ok=ok)
                else:
                    _w.rail_platform(r, t * 1000.0, train=True, snow=1.0,
                                     train_offset=self._train_offset(t))
                    self._draw_station(r, t)
            else:
                # Set geometry is cached in the renderer; only the animated light
                # and snow sprites need to be re-queued each frame.  Whichever
                # path built the set filled _BLOC_BEACONS: the live pack is
                # replayed verbatim, so this frame must not clear the list.
                if not _BLOC_BEACONS:
                    _bloc_beacons()
                self._draw_static_lights(r, t)
            bake_ok = True
        finally:
            if static:
                _w.static_end(r, ok=bake_ok)
                r.light = normal_light
        self._draw_train_door(r, t)
        self._draw_entrances(r, t)
        self.props.draw_world(
            r, t, TOWER_EYE, train_offset=self._train_offset(t),
            quiet_vigil=(t >= CUT_AT),
            reduced_motion=bool(getattr(STATE, "reduced_motion", False)),
            flash_scale=self._flash_scale())
        self._draw_yard_life(r, t)
        self._draw_volkov(r, t)
        self._draw_guards(r, t)
        self._draw_ucilev(r, t)
        self._draw_biribel(r, t)
        self._draw_fx(r, t)
        self._draw_death_fx(r, t)
        # Two-band blizzard: mid-field storm + fast wind-driven near flakes
        _w.snow3d(r, t * 1000.0, seed=72, n=max(24, int(84 * _perf.detail())),
                  spread=20, height=14, speed=1.7)
        if t < CUT_AT:
            _w.snow3d(r, t * 1000.0, seed=79, n=max(12, int(36 * _perf.detail())),
                      spread=9, height=7, speed=2.4)
        if use_gl:
            r.wetness = 0.44
            r.height_fog = (0.022, 0.0, 1.8, FOG)
            r.char_pop = 0.32 if t < CUT_AT else 0.0
            r.flush_to(r.surface, resolve=False)
        else:
            r.flush(r.surface)

        if t < CUT_AT and not self.dying and not self.volkov_failed:
            # second pass: viewmodel only, always on top of the world
            r.begin()
            self._draw_viewmodel(r)
            if use_gl and hasattr(r, "flush_overlay"):
                r.flush_overlay(r.surface, into_fbo=True)
            elif hasattr(r, "flush_overlay"):
                # transparent, region-limited readback (no surface upload)
                cover, rect = r.flush_overlay(r.surface, self._vm_overlay_bounds)
                if cover is None or rect is None:
                    self._vm_cover = cover
                else:
                    x, y, rw, rh = rect
                    if (cover[0] <= x + 1 or cover[1] <= y + 1
                            or cover[0] + cover[2] >= x + rw - 1
                            or cover[1] + cover[3] >= y + rh - 1):
                        # the gun may have moved past the read box: widen
                        self._vm_cover = None
                    else:
                        self._vm_cover = cover
            else:
                r.flush(r.surface)

        if use_gl:
            post = {
                "bloom": 0.40 if t < CUT_AT else 0.34,
                "bloom_knee": 0.78 if t < CUT_AT else 0.86,
                "dither_step": 0.0,
            }
            if t >= CUT_AT:
                post["lut"] = _fx.cine_curve()
            elif not self.dying:
                post["lut"] = _play_curve(self.wounded)
            r.present_to(surface, post=post)
        else:
            if t >= CUT_AT:
                _grade_cine(r.surface)
            elif not self.dying:
                _grade_play(r.surface, self.wounded)
            _present(r.surface, surface)
        draw_vignette(surface)
        if self.dying:
            self._draw_death_overlay(surface)
        elif self.volkov_failed:
            self._draw_fail_overlay(surface)
        elif t >= SHOT_AT:
            self._draw_cine_overlay(surface, t)
            self._draw_subtitle(surface, t)
        else:
            self._draw_hud(surface, t)

        fade = 0.0
        if t < 0.8:
            fade = 1.0 - t / 0.8
        elif t > FADE_AT:
            fade = clamp((t - FADE_AT) / (DURATION - SLOW_LAG - FADE_AT), 0.0, 1.0) ** 0.8
        self._resolution_blend(surface)
        if fade > 0:
            veil = _cache.get("fade_veil")
            if veil is None:
                veil = _cache["fade_veil"] = pygame.Surface((WIDTH, HEIGHT))
                veil.fill((0, 0, 0))
            veil.set_alpha(int(255 * fade))
            surface.blit(veil, (0, 0))
        # Frame-time watchdog: drop a render tier if this machine is not
        # holding the frame (perf.py).  The next frame rebuilds the renderer.
        _perf.govern("m6_train", surface=surface)
        return True

    def _resolution_blend(self, surface):
        """Cross-fade the frame after a governor tier change.

        Dropping the internal resolution mid-fight is otherwise a visible
        pop: the upscale keeps every object in the same place but all edges
        sharpen at once.  Two frames at 35 % / 70 % over the new frame read as
        a lens adjustment instead.  ``_snapshot_for_blend`` (top of ``draw``)
        grabs the pre-switch frame; both M6 scenes go through this.
        """
        n = _cache.get("blend") or 0
        prev = _cache.get("blend_prev")
        if n <= 0 or prev is None or prev.get_size() != surface.get_size():
            _cache.pop("blend", None)
            return
        prev.set_alpha(int(255 * (0.35 if n >= 2 else 0.70)))
        surface.blit(prev, (0, 0))
        prev.set_alpha(None)
        _cache["blend"] = n - 1

    def _snapshot_for_blend(self, surface):
        """Keep the last presented frame when the governor is about to change
        the render scale (called at the top of ``draw``, where *surface* still
        holds the previous frame)."""
        r = _cache.get("r")
        if r is None or (getattr(r, "_tex_w", r.w), getattr(r, "_tex_h", r.h)) == buffer_size():
            return
        snap = _cache.get("blend_prev")
        if snap is None or snap.get_size() != surface.get_size():
            snap = _cache["blend_prev"] = pygame.Surface(surface.get_size())
        snap.blit(surface, (0, 0))
        _cache["blend"] = 2

    def _flash_lights(self, t):
        """Transient point lights for muzzle flashes: the player's round warms
        the gun, hands and the crate in front of it; the freshest guard shot
        shares one more slot.  Gameplay only (the cinematic rigs are authored)."""
        if t >= CUT_AT or self.dying:
            return ()
        out = []
        age = t - self.flash_t
        if 0.0 <= age < 0.055:
            k = 1.0 - age / 0.055
            out.append({"pos": self._muzzle_world(), "color": (255, 198, 128),
                        "intensity": 2.4 * k, "range": 4.2})
        best = None
        for g in self.guards:
            if g.get("active") and g.get("alive"):
                ga = t - g.get("last_shot_t", -9.0)
                if 0.0 <= ga < 0.06 and (best is None or ga < best[0]):
                    best = (ga, g)
        if best is not None:
            ga, g = best
            x, y, z = g["pos"]
            out.append({"pos": (x, y + 1.4, z + 0.3), "color": (255, 206, 150),
                        "intensity": 1.8 * (1.0 - ga / 0.06), "range": 5.0})
        return tuple(out)

    def _draw_camera(self, r, t):
        if self.dying:
            # Continuous first-person collapse: no cut out to a third-person
            # camera.  The eye drops, rolls and tips up exactly where Biribel
            # was standing; the failure terminal follows the dark.
            d = self.death_t
            fall = _smooth(0.0, 1.55, d)
            eye0 = self.death_eye0 or (
                PLAYER_POS[0], PLAYER_POS[1] + PLAYER_EYE, PLAYER_POS[2])
            eye = (eye0[0] + 0.12 * fall,
                   eye0[1] - 1.55 * fall,
                   eye0[2] - 0.20 * fall)
            yaw = self.death_yaw + 22.0 * fall
            pitch = self.death_pitch + 24.0 * fall
            fwd = _forward(yaw, pitch)
            tgt = v_add(eye, fwd)
            roll = 40.0 * fall + math.sin(d * 7.0) * 1.6 * (1.0 - fall)
            r.set_camera(eye, tgt, 68.0, roll=roll)
            return
        if self.volkov_failed:
            eye, yaw, pitch = self._eye()
            fwd = _forward(yaw, pitch)
            roll = 4.0 * (1.0 - _smooth(0.0, 1.2, self.fail_t))
            r.set_camera(eye, v_add(eye, fwd), 68, roll=roll)
            return
        if t < CUT_AT:
            eye, yaw, pitch = self._eye()
            fwd = _forward(yaw, pitch)
            tgt = v_add(eye, fwd)
            r.set_camera(eye, tgt, 68.0 - 15.0 * self.ads,
                         roll=self.lean_roll * (1.0 - 0.65 * self.ads))
            return
        self._draw_cine_camera(r, t)

    def _cam(self, r, t, eye, tgt, fov, roll=0.0):
        """set_camera + the cinematic's impact jolt and breathing.  Both are
        deterministic sines of the dt clock and scale with reduced motion."""
        c = t - SHOT_AT
        tms = c * 1000.0
        hit_ms = (HIT_AT - SHOT_AT) * 1000.0
        dx, dy, sroll, _px = _fx.shake(tms, hit_ms, 520.0, 0.085)
        hh = 0.010 if c >= CINE_SHOT1_END else 0.004
        _fx.set_cam(r, tms, eye, tgt, fov, hh=hh, seed=7, roll=roll,
                    shk=(dx, dy, sroll, 0))

    def _draw_cine_camera(self, r, t):
        """Dedicated 6-shot post-shot cinematic (~21.5 s)."""
        c = t - SHOT_AT
        if t >= HIT_AT:
            _vp, _vq, _vy, vj = _volkov_death_state(t, self.volkov_delay)
            chest, head = vj["chest"], vj["head"]
        else:
            vp = _volkov_at(min(t, HIT_AT - 0.01), self.volkov_delay)[0]
            chest = (vp[0], vp[1] + 1.05, vp[2])
            head = (vp[0], vp[1] + 1.65, vp[2])

        if c < CINE_SHOT1_END:
            # Shot 1 (0.0-2.8 s): Almost Made It -> Shock Impact.
            # Front 3/4 from the open carriage doorway side, offset so the
            # sniper round slashes in on a stark upper-right diagonal into
            # Volkov's chest while Biribel sprints into frame from the right.
            k = _smooth(0.0, CINE_SHOT1_END, c)
            eye = (9.85 + 0.38 * k, 1.22 - 0.14 * k, -1.62 + 0.22 * k)
            live = (0.45 * chest[0] + 0.55 * head[0],
                    0.42 * chest[1] + 0.58 * head[1],
                    0.50 * chest[2] + 0.50 * head[2])
            roll = 1.9 * (1.0 - _smooth(0.0, 0.55, t - HIT_AT)) if t >= HIT_AT else 0.0
            self._cam(r, t, eye, live, 48.0 - 3.0 * k, roll=roll)
            return

        if c < CINE_SHOT2_END:
            # Shot 2 (2.8-9.5 s): The Catch & Wordless Vigil (3 paced beats).
            if c < 5.8:
                # 2A (2.8-5.8 s): Warm low eye-level two-shot with generous
                # headroom for Biribel and bottom margin for Volkov's face.
                k = _smooth(CINE_SHOT1_END, 5.8, c)
                eye = (9.95 + 0.18 * k, 1.06 - 0.04 * k, 2.96 - 0.16 * k)
                tgt = (11.72, 0.66 - 0.03 * k, 0.64)
                self._cam(r, t, eye, tgt, 43.0 - 2.0 * k,
                          roll=0.35 * math.sin(c * 0.7))
            elif c < 7.7:
                # 2B (5.8-7.7 s): Intimate close-up on Volkov's face, ember & hands.
                k = _smooth(5.8, 7.7, c)
                eye = (10.75 + 0.07 * k, 0.78 - 0.03 * k, 2.34 - 0.12 * k)
                tgt = (11.58, 0.30 - 0.02 * k, 0.78)
                self._cam(r, t, eye, tgt, 34.0 - 2.0 * k,
                          roll=0.25 * math.sin(c * 0.6))
            else:
                # 2C (7.7-9.5 s): Stillness - gentle pull-back before the doors shut.
                k = _smooth(7.7, CINE_SHOT2_END, c)
                eye = (9.65 - 0.20 * k, 1.08 + 0.04 * k, 2.75 + 0.18 * k)
                tgt = (11.74, 0.70, 0.60)
                self._cam(r, t, eye, tgt, 43.0 + 1.0 * k)
            return

        if c < CINE_SHOT3_END:
            # Shot 3 (9.5-13.0 s): Doors Shut, Warmth Dies & Train Departs.
            # Positioned IN FRONT of the platform safety chain (z <= 2.64) so
            # nothing crosses the lens, framing Biribel & Volkov lower-left and
            # the closing train doorway right-center.
            k = _smooth(CINE_SHOT2_END, CINE_SHOT3_END, c)
            eye = (9.15 - 0.20 * k, 1.24 + 0.14 * k, 2.62)
            tgt = (11.60 + 0.10 * k, 1.00 + 0.08 * k, -0.75 - 0.20 * k)
            self._cam(r, t, eye, tgt, 50.0 + 2.0 * k)
            return

        if c < CINE_SHOT4_END:
            # Shot 4 (13.0-15.2 s): The Turn.
            # Heroic medium close-up on Biribel (full headroom, cold moon rim).
            k = _smooth(CINE_SHOT3_END, CINE_SHOT4_END, c)
            eye = (10.72 + 0.16 * k, 1.24 - 0.02 * k, 2.26 - 0.18 * k)
            tgt = (12.18, 1.14 + 0.02 * k, 0.56)
            self._cam(r, t, eye, tgt, 34.0 - 4.0 * k)
            return

        if c < CINE_SHOT5_END:
            # Shot 5 (15.2-18.0 s): Ucilev on the Tower.
            # Elevated 3/4 profile telephoto framing Ucilev's silhouette with
            # full headroom, long sniper rifle over the parapet, red beacon,
            # and warm mullioned cabin window below.
            k = _smooth(CINE_SHOT4_END, CINE_SHOT5_END, c)
            eye = (13.35 + 0.28 * k, 8.70 + 0.16 * k, 4.90 + 0.24 * k)
            tgt = (TOWER_KNEE[0] - 0.08, TOWER_KNEE[1] + 0.56, TOWER_KNEE[2])
            self._cam(r, t, eye, tgt, 31.0 - 3.0 * k)
            return

        # Shot 6 (18.0-21.5 s): Rise & Seamless Handoff to Yard3D.
        # Glides from low over Biribel's shoulder beside Volkov directly into
        # Yard3D's exact opening over-the-shoulder framing ((9.96, 1.73, 1.26)
        # -> (14.50, 1.73, -7.65)) facing the advancing torch Guards & Signal Box.
        k = _smooth(CINE_SHOT5_END, CINE_SHOT6_END, c)
        k = k * k * (3.0 - 2.0 * k)
        eye = (10.25 + (9.96 - 10.25) * k,
               1.54 + (1.73 - 1.54) * k,
               2.38 + (1.26 - 2.38) * k)
        tgt = (12.22 + (14.50 - 12.22) * k,
               1.22 + (1.73 - 1.22) * k,
               -0.30 + (-7.65 + 0.30) * k)
        self._cam(r, t, eye, tgt, 53.0 + 7.0 * k)

    def _train_offset(self, t=None):
        return _train_offset_at(self.t if t is None else t)

    def _draw_station(self, r, t):
        # Main depot building with recessed dark brickwork, roof trim, and pillars
        _w.add(r, box(19.0, 2.4, 3.2, tex("brick", like=(24, 27, 33)),
                      center=(7.0, 1.2, 10.6), seg=5))
        _w.add(r, box(19.2, 0.35, 3.3, tex("concrete", like=(18, 20, 25)),
                      center=(7.0, 0.2, 10.6), seg=4))
        _w.add(r, box(19.8, 0.22, 3.9, tex("concrete", like=(38, 42, 50)),
                      center=(7.0, 2.48, 10.4), seg=5))

        # Structural steel columns along the platform wall
        for px in (-1.5, 3.0, 7.5, 12.0, 15.5):
            _w.add(r, box(0.24, 2.4, 0.28, tex("steel", like=(36, 40, 48), tint=True),
                          center=(px, 1.2, 8.98)))

        # Illuminated departure board with frame
        _w.add(r, box(4.4, 1.12, 0.14, (36, 40, 48), center=(-4.8, 2.0, 9.04)))
        _w.add(r, box(4.1, 0.92, 0.10, (14, 18, 24), center=(-4.8, 2.0, 8.98), emissive=True))
        _w.add(r, box(3.6, 0.08, 0.08, _fx.SODIUM, center=(-4.8, 2.28, 8.93), emissive=True))
        _w.add(r, box(2.4, 0.05, 0.08, (190, 210, 230), center=(-5.2, 1.95, 8.93), emissive=True))

        # Yellow tactile safety strip along the platform edge
        _w.add(r, box(34.0, 0.02, 0.16, tex("concrete", like=(172, 138, 54), tint=True),
                      center=(2.0, _SLOT_GROUND + 0.01, 3.15), seg=6))

        # Platform bollards and a bench to break the long empty edge
        for px in (-7.5, -4.5, -1.5, 5.5, 8.5, 12.5):
            _w.add(r, box(0.16, 0.72, 0.16, tex("steel", like=(38, 42, 50), tint=True),
                          center=(px, _SLOT_GROUND + 0.36, 3.9)))
            _w.add(r, box(0.22, 0.08, 0.22, (64, 68, 76), center=(px, _SLOT_GROUND + 0.74, 3.9)))
        _w.add(r, box(1.8, 0.08, 0.45, tex("crate", like=(66, 56, 44), tint=True),
                      center=(-5.8, _SLOT_GROUND + 0.42, 6.6)))
        _w.add(r, box(0.12, 0.40, 0.12, (40, 42, 46), center=(-6.6, _SLOT_GROUND + 0.20, 6.6)))
        _w.add(r, box(0.12, 0.40, 0.12, (40, 42, 46), center=(-5.0, _SLOT_GROUND + 0.20, 6.6)))

        # A few suitcases waiting on the platform
        for sx, sz, sc in ((-7.1, 6.6, (58, 46, 38)), (-4.4, 6.2, (44, 52, 44)),
                           (2.2, 6.5, (52, 44, 40))):
            _w.add(r, box(0.42, 0.28, 0.24, sc, center=(sx, _SLOT_GROUND + 0.14, sz)))
            _w.add(r, box(0.30, 0.05, 0.06, (26, 26, 28), center=(sx, _SLOT_GROUND + 0.30, sz)))

        # Streetlamps with base post, overhang arm, and warm sodium fixture
        for x in (-10.0, 0.0, 10.0):
            _w.add(r, box(0.22, 0.45, 0.22, (28, 30, 36), center=(x, 0.22 + _SLOT_GROUND, 7.5)))
            _w.add(r, box(0.10, 3.6, 0.10, (36, 40, 46), center=(x, 1.8 + _SLOT_GROUND, 7.5)))
            _w.add(r, box(0.12, 0.08, 0.70, (36, 40, 46), center=(x, 3.62 + _SLOT_GROUND, 7.20)))
            _w.add(r, box(0.46, 0.14, 0.34, (P.SODIUM_PALE), center=(x, 3.56 + _SLOT_GROUND, 6.95), emissive=True))
            lid = "street_%d" % ({-10.0: 0, 0.0: 1, 10.0: 2}[x])
            if lid not in self.props.broken_lamps:
                r.add_sprite((x, 3.50 + _SLOT_GROUND, 6.95),
                             _fx.sodium_lamp(t * 1000.0, seed=80 + int(x),
                                             radius_m=1.45, intensity=0.72),
                             layer=_fx.FX_LAYER)

        # Detailed cargo crates: wooden pallet base, main body, slat trim, and snow cap
        for idx, (cx, cz, hw, hd, top) in enumerate(_CRATES):
            h = top - _SLOT_GROUND
            # Dark pallet base
            _w.add(r, box(hw * 2 + 0.08, 0.10, hd * 2 + 0.08, (34, 28, 22),
                          center=(cx, _SLOT_GROUND + 0.05, cz)))
            # Crate body (alternating olive-drab military cases and dark wood)
            body_col = tex("crate", like=(48, 52, 44) if idx % 2 == 0 else (56, 44, 34),
                           tint=True)
            trim_col = (68, 72, 62) if idx % 2 == 0 else (76, 60, 46)
            _w.add(r, box(hw * 1.94, h - 0.14, hd * 1.94, body_col,
                          center=(cx, _SLOT_GROUND + 0.10 + (h - 0.14) * 0.5, cz), seg=2))
            # Reinforcing horizontal band & top lid
            _w.add(r, box(hw * 2.02, 0.10, hd * 2.02,
                          tex("steel", like=trim_col, tint=True),
                          center=(cx, _SLOT_GROUND + h * 0.55, cz)))
            _w.add(r, box(hw * 2.04, 0.08, hd * 2.04,
                          tex("crate", like=trim_col, tint=True),
                          center=(cx, top - 0.03, cz)))
            # Thin snow dusting on top of the crate
            _w.add(r, box(hw * 1.85, 0.03, hd * 1.85, tex("snow", like=(185, 195, 210)),
                          center=(cx, top + 0.02, cz)))

        # Platform construction: poured slab joints, salt bloom, wet patches
        # and the grime line along the coping.  Flat geometry reads at any
        # resolution, unlike a single huge concrete face.
        from engine3d import Mesh
        from engine3d.core import quad_xz
        detail = Mesh()
        add = detail.add
        for px in range(-19, 21, 4):
            add(box(0.035, 0.006, 4.55, (38, 42, 50),
                    center=(px, _SLOT_GROUND + 0.006, 5.25)))
        for pz in (3.35, 5.15, 6.95):
            add(box(40.8, 0.005, 0.03, (43, 47, 54),
                    center=(0.0, _SLOT_GROUND + 0.006, pz)))
        for i, (px, pz, pw, pd, col) in enumerate((
                (-12.8, 4.25, 4.2, 1.15, (54, 61, 72)),
                (-2.0, 5.85, 3.4, 0.92, (49, 58, 70)),
                (7.7, 4.05, 4.6, 1.05, (52, 60, 71)),
                (15.1, 6.15, 2.7, 0.85, (56, 63, 75)))):
            add(quad_xz(px - pw * 0.5, pz - pd * 0.5, px + pw * 0.5,
                        pz + pd * 0.5, _SLOT_GROUND + 0.008, col))
            add(quad_xz(px - pw * 0.25, pz - pd * 0.18, px + pw * 0.2,
                        pz + pd * 0.15, _SLOT_GROUND + 0.009,
                        (78, 91, 112)))
        add(box(40.0, 0.016, 0.07, (31, 34, 40),
                center=(0.0, _SLOT_GROUND + 0.009, 3.24)))
        # wall panel pilasters and a deeper plinth under the waiting room
        for px in (-15.8, -11.8, -7.8, -3.8, 4.2, 8.2, 12.2, 16.2):
            add(box(0.22, 2.05, 0.10, (30, 34, 41),
                    center=(px, 1.08, 8.94)))
            add(box(0.30, 0.08, 0.14, (57, 61, 69),
                    center=(px, 2.12, 8.90)))
        add(box(33.0, 0.20, 0.10, (25, 28, 34), center=(0.7, 0.09, 8.96)))
        _w.add(r, detail)

        self._draw_platform_dressing(r, t)

    def _draw_platform_dressing(self, r, t):
        """The platform is a real station, not a corridor: a service catwalk
        for the marksman, a lit station wall, luggage and barriers in the
        foreground, and a freight yard beyond the carriage.  Everything here
        is authored cover/dressing - the fight paths stay in the open lanes.
        """
        from engine3d import Mesh
        m = Mesh()
        add = m.add
        G = _SLOT_GROUND

        # Foreground personal sandbag/crate barricade right in front of Biribel
        _tc.draw_cover_barricade(add)

        # ── roof parapet along the station wall ────────────────────────
        for x in range(-14, 18, 2):
            add(box(0.06, 0.72, 0.06, (58, 62, 70), center=(x, 2.76, 9.00)))
        add(box(31.0, 0.06, 0.06, (72, 76, 84), center=(1.5, 3.12, 9.00)))
        add(box(31.0, 0.04, 0.04, (48, 52, 60), center=(1.5, 2.72, 9.00)))

        # ── canopy over the wall side, with hanging work lamps ─────────
        add(box(33.0, 0.20, 2.55, tex("metal_rib", like=(28, 31, 38), tint=True),
                center=(0.5, 4.05, 9.30), seg=8))
        add(box(33.0, 0.04, 2.35, (168, 178, 194), center=(0.5, 4.16, 9.30), seg=8))
        for x in (-15.0, -8.0, 0.0, 8.0, 16.0):
            add(box(0.14, 3.4, 0.14, (34, 38, 44), center=(x, 2.1, 10.35)))
            add(box(0.34, 0.10, 0.34, (46, 50, 58), center=(x, 3.52, 8.55)))
            add(box(0.20, 0.06, 0.20, (P.SODIUM_PALE), center=(x, 3.45, 8.55),
                    emissive=True))
            r.add_sprite((x, 3.42, 8.55),
                         _fx.sodium_lamp(t * 1000.0, seed=120 + int(x),
                                         radius_m=2.25, intensity=0.48),
                         layer=_fx.FX_LAYER)

        # ── left wing of the station: the dark behind the player ───────
        add(box(15.0, 2.0, 1.8, tex("brick", like=(22, 24, 30)), center=(-9.6, 1.0, 10.7),
                seg=6))
        add(box(15.5, 0.16, 2.0, tex("concrete", like=(42, 46, 54)),
                center=(-9.6, 2.06, 10.7), seg=6))
        for wx in (-14.0, -10.5, -6.5):
            add(box(1.45, 0.64, 0.05, (P.SODIUM_PALE), center=(wx, 1.48, 9.78),
                    emissive=True))
            add(box(1.62, 0.80, 0.04, (38, 40, 46), center=(wx, 1.48, 9.81)))
            r.add_sprite((wx, 1.48, 9.74),
                         _fx.window_glow((P.SODIUM), 0.95, 0.60, 0.20),
                         layer=_fx.FX_LAYER)

        # ── station wall detail: windows, door, clock, posters, pipes ──
        # The platform runs on to the wall, so the doors open onto it.
        add(box(19.0, 0.58, 1.34, tex("concrete", like=(62, 66, 74)),
                center=(7.0, 0.29, 8.34), seg=4))
        for wx in (0.4, 7.6, 11.2):
            add(box(1.55, 0.82, 0.05, (38, 40, 46), center=(wx, 1.55, 8.98)))
            add(box(1.38, 0.66, 0.03, (P.SODIUM_PALE), center=(wx, 1.55, 8.94),
                    emissive=True))
            add(box(1.46, 0.06, 0.04, (20, 22, 26), center=(wx, 1.90, 8.93)))
            add(box(1.46, 0.06, 0.04, (20, 22, 26), center=(wx, 1.20, 8.93)))
            r.add_sprite((wx, 1.55, 8.90),
                         _fx.window_glow((P.SODIUM), 1.05, 0.82, 0.18),
                         layer=_fx.FX_LAYER)
        # The two Guard doors and their gooseneck lamps.  Only the frame and
        # the lit hallway behind the opening are set: the leaf swings live
        # (``_draw_entrances``) when the squad comes out.
        for di, dx in enumerate(sorted(DOOR_X.values())):
            add(box(1.25, 1.72, 0.10, (30, 34, 40),
                    center=(dx, _SLOT_GROUND + 0.86, 8.97)))
            add(box(1.02, 1.62, 0.03, (P.SODIUM_PALE),
                    center=(dx, _SLOT_GROUND + 0.81, 8.93), emissive=True))
            add(box(1.40, 0.05, 0.40, (40, 42, 48),
                    center=(dx, _SLOT_GROUND + 0.02, 8.70)))
            add(box(0.10, 0.10, 0.34, (36, 40, 48), center=(dx, 2.48, 8.72)))
            add(box(0.30, 0.08, 0.26, (P.SODIUM_PALE), center=(dx, 2.40, 8.58),
                    emissive=True))
            r.add_sprite((dx, 2.37, 8.55),
                         _fx.sodium_lamp(t * 1000.0, seed=133 + di,
                                         radius_m=1.5, intensity=0.55),
                         layer=_fx.FX_LAYER)
        # station clock
        add(box(0.58, 0.58, 0.06, (18, 20, 24), center=(6.4, 2.06, 8.96)))
        add(box(0.46, 0.46, 0.03, (238, 230, 202), center=(6.4, 2.06, 8.92),
                emissive=True))
        add(box(0.035, 0.17, 0.02, (20, 22, 26), center=(6.4, 2.12, 8.90)))
        add(box(0.13, 0.035, 0.02, (20, 22, 26), center=(6.46, 2.06, 8.90)))
        # faded painted notices on the platform side of the wall
        for px, pc, text in ((2.0, (122, 54, 46), "БДИТЕЛЬНОСТЬ"),
                             (10.8, (44, 72, 98), "СЛАВА ТРУДУ")):
            B.board(add, text, (px, 1.28, 8.93), "+z", px=0.055, col=(196, 190, 174),
                    bg=pc, margin=1)
        # station name over the clock, on the same wall
        B.board(add, "УЧИЛЕВ", (6.4, 2.62, 8.93), "+z", px=0.09,
                col=B.LETTER_CREAM, bg=(30, 52, 86), margin=2)
        # conduits and wall pipes
        for px in (1.2, 9.4, 13.2):
            add(box(0.07, 1.78, 0.07, (48, 52, 60), center=(px, 1.32, 8.92)))
        add(box(18.0, 0.07, 0.07, (44, 48, 56), center=(7.0, 2.26, 8.92)))
        add(box(18.0, 0.14, 0.16, (156, 166, 182), center=(7.0, 0.66, 8.86)))

        # ── foreground furniture: luggage, bench, bins, ticket machine ─
        # luggage trolley, right where the player is standing at the start
        add(box(1.92, 0.10, 0.92, (52, 48, 42), center=(-8.8, 0.86, 6.45)))
        for wx, wz in ((-9.62, 6.10), (-9.62, 6.80), (-7.98, 6.10), (-7.98, 6.80)):
            add(box(0.10, 0.52, 0.10, (34, 36, 40), center=(wx, 0.55, wz)))
        add(box(0.08, 1.12, 0.08, (34, 36, 40), center=(-7.92, 1.06, 6.45)))
        add(box(0.08, 0.08, 0.74, (34, 36, 40), center=(-7.92, 1.60, 6.45)))
        add(box(0.66, 0.38, 0.42, (58, 46, 38), center=(-8.92, 1.12, 6.45)))
        add(box(0.55, 0.27, 0.36, (44, 52, 44), center=(-8.78, 1.44, 6.45)))
        add(box(0.62, 0.03, 0.40, (184, 192, 206), center=(-8.78, 1.58, 6.45)))
        # bench against the wall
        add(box(2.25, 0.10, 0.55, (62, 54, 42), center=(2.6, 1.05, 6.85)))
        add(box(2.25, 0.52, 0.08, (62, 54, 42), center=(2.6, 1.39, 7.10)))
        for bx in (1.65, 3.55):
            add(box(0.09, 0.55, 0.42, (40, 42, 46), center=(bx, 0.82, 6.85)))
        add(box(2.25, 0.03, 0.50, (178, 188, 204), center=(2.6, 1.11, 6.85)))
        # bin and newspaper box
        add(box(0.46, 0.78, 0.46, (38, 48, 42), center=(7.4, 0.97, 6.82)))
        add(box(0.54, 0.08, 0.54, (30, 36, 32), center=(7.4, 1.38, 6.82)))
        add(box(0.48, 0.03, 0.48, (176, 186, 202), center=(7.4, 1.43, 6.82)))
        add(box(0.52, 1.12, 0.44, (40, 58, 84), center=(10.3, 1.14, 6.88)))
        add(box(0.40, 0.34, 0.02, (228, 232, 226), center=(10.3, 1.26, 6.65),
                emissive=True))
        # ticket machine by the Guard door
        add(box(0.96, 1.78, 0.56, (46, 52, 60), center=(12.6, 1.47, 8.42)))
        add(box(0.62, 0.38, 0.04, (120, 190, 176), center=(12.6, 1.66, 8.12),
                emissive=True))
        add(box(0.52, 0.10, 0.05, (228, 190, 116), center=(12.6, 1.20, 8.12),
                emissive=True))
        add(box(0.42, 0.03, 0.42, (174, 184, 200), center=(12.6, 2.37, 8.42)))

        # ── platform edge: safety posts and chains, snow drifts ───────
        for x in (-16.0, -12.0, -8.0, -4.0, 0.0, 4.0, 8.0, 12.0, 16.0):
            add(box(0.09, 0.94, 0.09, (44, 46, 52), center=(x, G + 0.47, 3.0)))
            add(box(0.17, 0.05, 0.17, (64, 66, 72), center=(x, G + 0.96, 3.0)))
        for x in range(-14, 16, 4):
            add(box(3.88, 0.035, 0.035, (70, 72, 78), center=(x, G + 0.70, 3.0)))
        for i, x in enumerate((-19.0, -15.0, -11.0, -7.0, -3.0, 1.0, 5.0, 9.0, 13.0, 17.0)):
            add(box(2.6, 0.14 + 0.03 * (i % 3), 0.52, tex("snow", like=(158, 168, 184)),
                    center=(x, G + 0.07 + 0.015 * (i % 3), 2.92), seg=2))
        # stacked pallets / sleepers at the east end
        for i in range(4):
            add(box(1.9, 0.10, 0.62,
                    tex("sleeper", like=(44, 36, 28) if i % 2 else (54, 46, 34)),
                    center=(18.2 - i * 0.10, G + 0.05 + i * 0.11, 5.9 + i * 0.06)))
        add(box(1.94, 0.03, 0.64, (174, 184, 200),
                center=(17.9, G + 0.48, 6.1)))

        # ── east ramp: steps off the platform end, the service road the
        # troop truck comes up, and its level crossing past the carriage ─
        for i in range(3):
            top = G - 0.145 * (i + 1)
            add(box(0.50, top, 1.40, tex("concrete", like=(58, 62, 70)),
                    center=(21.25 + 0.5 * i, top * 0.5, 5.9)))
            add(box(0.50, 0.02, 1.30, (170, 180, 196),
                    center=(21.25 + 0.5 * i, top + 0.01, 5.9)))
        add(box(3.4, 0.012, 46.0, tex("snow_trod", like=(40, 44, 54)),
                center=(TRUCK_X, 0.008, -9.0), seg=6))
        for side in (-1, 1):
            # ploughed snow either side, broken where the road crosses the bed
            for z0, z1 in ((-32.0, -6.4), (2.9, 14.0)):
                add(box(0.45, 0.10, z1 - z0, tex("snow", like=(150, 160, 178)),
                        center=(TRUCK_X + side * 1.95, 0.05, (z0 + z1) * 0.5),
                        seg=4))
        add(box(3.0, 0.14, 4.4, (58, 50, 40), center=(TRUCK_X, 0.10, 0.0)))

        # ── the yard beyond the carriage: silhouettes, gantries, wires ─
        # (relay hut moved east off the truck's service road)
        add(box(2.0, 3.4, 1.6, tex("metal_rib", like=(24, 27, 33), tint=True),
                center=(28.8, 1.7, -9.6)))
        add(box(0.12, 5.2, 0.12, (30, 34, 40), center=(28.0, 2.6, -7.2)))
        add(box(0.52, 0.20, 0.52, (235, 60, 40), center=(28.0, 5.24, -7.2),
                emissive=True))
        r.add_sprite((28.0, 5.24, -7.2), _fx.beacon((240, 70, 50), 0.35,
                                                  t * 1000.0, phase=0.41),
                     layer=_fx.FX_LAYER)
        for gx in (-7.0, 13.0):
            add(box(0.18, 6.3, 0.18, (36, 40, 48), center=(gx, 3.15, 1.8)))
            add(box(0.18, 6.3, 0.18, (36, 40, 48), center=(gx, 3.15, -7.2)))
            add(box(0.16, 0.16, 9.2, (36, 40, 48), center=(gx, 6.25, -2.7)))
            add(box(0.50, 0.34, 0.30, (P.SODIUM_PALE), center=(gx, 6.02, -2.7),
                    emissive=True))
        _yard_set(add)
        # layer 2, not 0: every box face in this scene is painter layer 2, so
        # a layer-0 wire sorts behind the whole world - including the sky-side
        # carriage it is strung over - and the gantry run read as bare masts.
        self._draw_yard_wires(r)

        # ── far yard silhouette ──────────────────────────────────────
        # Read the SKY_HORIZON / YARD_DARK note at the top of the module
        # before changing a colour down here.  Everything in this block is
        # authored DARKER than the sky and lifts with distance: the fog
        # colour is the sky colour, so a mass that is lighter than the
        # backdrop can only converge to it.
        def far_col(d):
            k = clamp((d - 26.0) / 44.0, 0.0, 1.0)
            return tuple(int(YARD_DARK[i] + (YARD_HAZY[i] - YARD_DARK[i]) * k)
                         for i in range(3))

        def far_dist(px, pz):
            return math.hypot(px - PLAYER_POS[0], pz - PLAYER_POS[2])

        # A ridge seals the horizon: between the masses the sky used to meet
        # the ballast on a ruled, empty edge.  Axis-aligned blocks on a ring
        # around the eye - no rotation, so no handedness to get wrong.
        ridge_col = far_col(_YARD_RIDGE_R)
        ring = range(0, 30) if _FULL_SET else range(0, 17, 2)
        skip = () if _FULL_SET else ("bottom", "back")
        for i in ring:  # the platform view: every other ridge, its arc only
            a = math.radians(-56.0 + i * 12.0)
            rx = PLAYER_POS[0] + _YARD_RIDGE_R * math.sin(a)
            rz = PLAYER_POS[2] - _YARD_RIDGE_R * math.cos(a)
            rh = 3.0 + 1.1 * _vm_noise(rx, 0.0, rz, 3)
            add(box(19.0, rh, 14.0, ridge_col,
                    center=(rx, rh * 0.5 - 0.6, rz), skip=skip))

        # Warehouses, sheds and silos across the yard.
        # View cull: skip masses outside the player's reachable yaw range
        base_yaw = BASE_YAW
        yaw_limit = YAW_LIMIT + 10  # extra margin for safety
        for sx, sz, sw, sh, sd, rows, cols in _YARD_MASSES:
            if not _yaw_vis(sx, sz, yaw_limit):
                continue  # mass is behind the player
            mat_name = ("brick" if int(abs(sx)) % 3 == 0 else
                        "metal_rib" if int(abs(sx)) % 3 == 1 else "concrete")
            add(box(sw, sh, sd,
                    tex(mat_name, like=far_col(far_dist(sx, sz)), tint=True),
                    center=(sx, sh * 0.5, sz), seg=3, skip=skip))
            # A lit loading bay and roofline keep the biggest silhouettes from
            # reading as unlit black walls at the yard's focal distance.
            face = sz + sd * 0.5 + 0.04
            add(box(sw * 0.56, 0.34, 0.06, (236, 186, 116),
                    center=(sx - sw * 0.08, 2.15, face + 0.01),
                    emissive=True))
            add(box(0.16, 0.22, 0.06, (255, 218, 154),
                    center=(sx + sw * 0.27, 2.52, face + 0.02),
                    emissive=True))
            add(box(sw * 0.92, 0.07, 0.06, (44, 48, 56),
                    center=(sx, sh - 0.45, face + 0.01)))
            if sh >= 10.0:
                add(box(sw * 0.35, 0.14, 0.06, (156, 84, 62),
                        center=(sx + sw * 0.12, sh - 1.2, face + 0.02),
                        emissive=True))
            for ry in range(rows):
                wy = sh * (0.30 + 0.22 * ry)
                for ci in range(cols):
                    wx = sx + sw * (-0.34 + 0.68 * ci / max(1, cols - 1))
                    n = _vm_noise(wx, wy, sz, 5)
                    if n < 0.50:
                        add(box(0.74, 0.52, 0.04, (18, 21, 28),
                                center=(wx, wy, face + 0.015)))
                        continue
                    add(box(0.76, 0.54, 0.06,
                            (246, 202, 134) if n > 0.60 else (170, 146, 108),
                            center=(wx, wy, face), emissive=True))
                    add(box(0.88, 0.06, 0.14, (36, 39, 46),
                            center=(wx, wy - 0.33, face + 0.04)))
            if sh >= 9.0:
                add(box(0.26, 0.26, 0.26, (228, 56, 42),
                        center=(sx + sw * 0.34, sh + 0.18, sz), emissive=True))
            if (sx, sz) == (20.0, -29.5):
                B.letters(add, "ЗАВОД", (sx, sh - 2.1, face + 0.03), "+z",
                          px=0.27, col=(255, 108, 76), emissive=True)
        r.add_sprite((20.0, 3.8, -26.4),
                     _fx.haze((168, 176, 194), 8.0, t * 1000.0, seed=610,
                              intensity=0.07), layer=_fx.FX_LAYER)

        # Chimney stacks: vertical breaks in a horizon of flat-topped boxes.
        # The smokestack tapers and carries its own red/pale bands and its
        # lamps, so it is the only thing on the far skyline with an outline.
        # _bloc_beacons() mirrors this cull for frames that reuse the cache.
        _BLOC_BEACONS.clear()
        for cx_s, cz_s, ch in _YARD_STACKS:
            if not _yaw_vis(cx_s, cz_s, yaw_limit):
                continue
            body = far_col(far_dist(cx_s, cz_s))
            band = tuple(min(255, c + int((255 - c) * 0.25)) for c in body)
            _BLOC_BEACONS.extend(B.smokestack(add, cx_s, cz_s, ch, base=1.6, top=0.9,
                                              body=body, band=band))

        # The town behind the far masses: a second row of panel blocks, only
        # the facades the player can see.  Same yaw cull as the masses.
        for i, (bx, bz, bw, bh) in enumerate(_YARD_BLOCS):
            if not _yaw_vis(bx, bz, yaw_limit):
                continue
            bd = 10.0
            B.panel_block(add, bx, bz, bw, bh, bd, "+z", seed=500 + i,
                          col=far_col(far_dist(bx, bz)), lit=0.22, budget=24,
                          balconies=False)
            if bh == max(h for _x, _z, _w, h in _YARD_BLOCS):
                pos, face = B.roof_sign_pos(bx, bz, bw, bh, bd, "+z")
                B.letters(add, "СЛАВА ТРУДУ", pos, face, px=0.5, col=B.NEON_RED,
                          emissive=True)

        # A radio mast on the north-west corner, inside the cull.
        if _yaw_vis(*_RADIO_MAST[:2], yaw_limit):
            _BLOC_BEACONS.extend(B.radio_mast(add, *_RADIO_MAST))

        for fx, fz in ((-22.0, -14.0), (30.0, -13.0)):
            add(box(0.14, 6.4, 0.14, (32, 36, 44), center=(fx, 3.2, fz)))
            add(box(0.55, 0.24, 0.35, (P.SODIUM_PALE), center=(fx, 6.45, fz),
                    emissive=True))

        self._yard_sprites(r, t * 1000.0)

        # ── atmosphere: window spill, steam, a warming barrel ─────────
        r.add_sprite((5.6, G + 0.25, 6.15),
                     _fx.haze((190, 200, 214), 1.9, t * 1000.0, seed=137,
                              intensity=0.10),
                     layer=_fx.FX_LAYER)
        add(box(0.62, 0.03, 0.62, (28, 30, 34), center=(5.6, G + 0.015, 6.15)))
        add(box(0.50, 0.06, 0.50, (34, 36, 40), center=(-18.2, G + 0.10, 8.55)))
        add(box(0.58, 0.78, 0.58, (42, 38, 34), center=(-18.2, G + 0.48, 8.55)))
        add(box(0.44, 0.08, 0.44, (255, 120, 54), center=(-18.2, G + 0.90, 8.55),
                emissive=True))
        r.add_sprite((-18.2, G + 1.05, 8.55),
                     _fx.glow((255, 140, 66), 1.7, t * 1000.0, flicker=0.16,
                              seed=139, intensity=0.55),
                     layer=_fx.FX_LAYER)
        r.add_sprite((-18.2, G + 1.32, 8.55),
                     _fx.cig_smoke(t * 1000.0, seed=139, drift=(0.10, -0.42),
                                   intensity=0.16, life_ms=3200),
                     layer=_fx.FX_LAYER)

        # Baked geometry loses the per-frame point-light pools, so put the
        # warm spill back as depth-masked floor sprites under each lamp.
        # These are ADDITIVE: the old rig stacked eleven overlapping pools and
        # the platform came out one flat beige sheet with no dark between the
        # lamps.  Fewer, tighter, dimmer - the pools have to read as pools.
        if r.backend != "gl":            # GL: lamp pools (SET_POOLS)
            for lx in (-13.0, -9.0, 0.0, 9.0):
                r.add_sprite((lx, G + 0.055, 6.10),
                             _fx.window_glow((P.SODIUM), 3.0, 0.92, 0.36,
                                             t * 1000.0, seed=151 + int(lx)),
                             layer=_fx.FX_LAYER)
                r.add_sprite((lx, G + 0.05, 3.55),
                             _fx.window_glow((P.SODIUM), 1.8, 0.54, 0.17,
                                             t * 1000.0, seed=181 + int(lx)),
                             layer=_fx.FX_LAYER)
            for lx in (-6.0, 8.0):
                r.add_sprite((lx, G + 0.05, 7.0),
                             _fx.window_glow((P.SODIUM), 1.7, 0.55, 0.20,
                                             t * 1000.0, seed=160 + int(lx)),
                             layer=_fx.FX_LAYER)
            r.add_sprite((10.9, G + 0.06, 3.2),
                         _fx.window_glow((P.SODIUM), 2.0, 0.66, 0.26,
                                         t * 1000.0, seed=171),
                         layer=_fx.FX_LAYER)

        _w.add(r, m)

    def _yard_sprites(self, r, tm):
        """Beacons and light pollution for the far yard.

        Called from BOTH ``_draw_platform_dressing`` (the bake frame) and
        ``_draw_static_lights`` (every other frame).  Geometry is cached by
        ``static_scene``; sprites are not, so a sprite queued only in the
        dressing pass exists on exactly one frame of the whole scene.
        """
        for sx, sz, sw, sh, _sd, _rows, _cols in _YARD_MASSES:
            if sh < 9.0:
                continue
            r.add_sprite((sx + sw * 0.34, sh + 0.18, sz),
                         _fx.beacon((236, 64, 48), 0.28, tm,
                                    phase=0.13 + (int(sx) % 7) * 0.11),
                         layer=_fx.FX_LAYER)
        for i, (lx, ly, lz) in enumerate(_BLOC_BEACONS):
            r.add_sprite((lx, ly, lz),
                         _fx.beacon((236, 64, 48), 0.26, tm,
                                    phase=0.37 * i),
                         layer=_fx.FX_LAYER)
        # The cold band over the yard now lives in the sky's sodium horizon
        # tint (B4): a 15 m screen-facing haze disc stood up like a wall.
        # The siding behind the carriage is only seen once the cinematic
        # starts (the carriage hides it from the player's post), so its
        # lights cost nothing during the fight.
        if tm >= CUT_AT * 1000.0:
            _yard_set_sprites(r, tm)

    def _draw_yard_wires(self, r):
        """Gantry catenary over the yard, layer 2 so it sorts with the world."""
        for wz in (-1.5, 1.5):
            r.add_line3d((-30.0, 6.02, wz), (-7.0, 6.02, wz), (44, 48, 58), 1, layer=2)
            r.add_line3d((-7.0, 6.02, wz), (13.0, 6.02, wz), (44, 48, 58), 1, layer=2)
            r.add_line3d((13.0, 6.02, wz), (30.0, 6.02, wz), (44, 48, 58), 1, layer=2)

    def _draw_static_lights(self, r, t, train_offset=0.0, snow_n=100,
                            beacon=False):
        """Animated sprites for the baked set (lamps, window spill, snow).

        Geometry is cached by ``static_scene``; these callbacks change with
        the clock, so they are queued every frame.  ``train_offset``/``snow_n``/
        ``beacon`` let the post-cut replay match the live set builder it
        replaces (which queues 120 snow lines, a lit tower beacon and train
        glows that slide with the departure).
        """
        tm = t * 1000.0
        G = _SLOT_GROUND
        tx = float(train_offset)
        # waiting-train windows: cluster glows, door spill, rear marker
        for x in (-12.0, 0.0, 9.0, 15.0, 21.0):
            r.add_sprite((tx + x, 2.45, -2.80),
                         _fx.window_glow((P.SODIUM), 2.4, 0.9, 0.24),
                         layer=_fx.FX_LAYER)
        if r.backend != "gl":            # GL: carriage spill via _dynamic_pools
            for x in (6.0, 11.0, 16.0):
                r.add_sprite((tx + x, 0.10, -2.45),
                             _fx.window_glow((P.SODIUM), 2.4, 0.6, 0.16),
                             layer=_fx.FX_LAYER)
        r.add_sprite((tx + TRAIN_DOOR_X, 1.85, -2.80),
                     _fx.window_glow((P.SODIUM), 1.2, 1.4, 0.22),
                     layer=_fx.FX_LAYER)
        r.add_sprite((tx - 23.02, 2.0, -2.80),
                     _fx.beacon((228, 56, 42), 0.22, tm, phase=0.29),
                     layer=_fx.FX_LAYER)
        if beacon:
            r.add_sprite((19.0, 8.72, 7.9),
                         _fx.beacon((240, 70, 50), 0.25, tm, phase=0.55),
                         layer=_fx.FX_LAYER)
        # floodlight masts
        for i, x in enumerate((-18.0, -6.0, 6.0, 18.0)):
            r.add_sprite((x, 8.0, 11.3),
                         _fx.sodium_lamp(tm, seed=50 + i, radius_m=2.8,
                                         intensity=0.55),
                         layer=_fx.FX_LAYER)
            r.add_sprite((x, 0.6, 8.0),
                         _fx.haze((220, 210, 190), 4.0, tm, seed=50 + i,
                                  intensity=0.10),
                         layer=_fx.FX_LAYER)
        # street lamps.  B6: a halo may not reach the ground the pool
        # already lights; radius <= mast height * 0.35.
        for si, x in enumerate((-10.0, 0.0, 10.0)):
            if ("street_%d" % si) in self.props.broken_lamps:
                continue
            r.add_sprite((x, 3.50 + G, 6.95),
                         _fx.sodium_lamp(tm, seed=80 + int(x), radius_m=1.45,
                                         intensity=0.72),
                         layer=_fx.FX_LAYER)
        # two hero lamps keep a tapered shaft; the rest are head + halo only
        for hi, x in enumerate((0.0, 10.0)):
            if ("street_%d" % (hi + 1)) in self.props.broken_lamps:
                continue
            r.add_sprite((x, 3.50 + G, 6.95),
                         _fx.light_shaft((255, 196, 120), 3.2, 0.34, 1.25,
                                         tm, seed=90 + hi, intensity=0.22),
                         layer=_fx.FX_LAYER)
        for hi, x in enumerate((-18.0, 18.0)):
            r.add_sprite((x, 8.0, 11.3),
                         _fx.light_shaft((120, 154, 204), 6.0, 0.6, 2.0,
                                         tm, seed=96 + hi, intensity=0.09),
                         layer=_fx.FX_LAYER)
        # canopy work lamps
        canopy_ids = {-8.0: "canopy_0", 0.0: "canopy_1", 8.0: "canopy_2"}
        for x in (-15.0, -8.0, 0.0, 8.0, 16.0):
            if canopy_ids.get(x) in self.props.broken_lamps:
                continue
            r.add_sprite((x, 3.42, 8.55),
                         _fx.sodium_lamp(tm, seed=120 + int(x),
                                         radius_m=1.2, intensity=0.48),
                         layer=_fx.FX_LAYER)
        # station windows + left-wing windows
        for wx in (0.4, 7.6, 11.2):
            r.add_sprite((wx, 1.55, 8.90),
                         _fx.window_glow((P.SODIUM), 1.05, 0.82, 0.18),
                         layer=_fx.FX_LAYER)
        for wx in (-14.0, -10.5, -6.5):
            r.add_sprite((wx, 1.48, 9.74),
                         _fx.window_glow((P.SODIUM), 0.95, 0.60, 0.20),
                         layer=_fx.FX_LAYER)
        for di, dx in enumerate(sorted(DOOR_X.values())):
            r.add_sprite((dx, 2.37, 8.55),
                         _fx.sodium_lamp(tm, seed=133 + di, radius_m=0.8,
                                         intensity=0.55),
                         layer=_fx.FX_LAYER)
        r.add_sprite((28.0, 5.24, -7.2),
                     _fx.beacon((240, 70, 50), 0.35, tm, phase=0.41),
                     layer=_fx.FX_LAYER)
        r.add_sprite((5.6, G + 0.25, 6.15),
                     _fx.haze((190, 200, 214), 1.9, tm, seed=137,
                              intensity=0.10),
                     layer=_fx.FX_LAYER)
        for i, (hx, hz, hr) in enumerate(((-12.0, 4.8, 3.4),
                                          (2.0, 3.9, 2.8),
                                          (14.0, 4.6, 3.2))):
            r.add_sprite((hx, 0.42, hz),
                         _fx.haze((172, 186, 208), hr, tm, seed=520 + i,
                                  intensity=0.075),
                         layer=_fx.FX_LAYER)
        r.add_sprite((-18.2, G + 1.05, 8.55),
                     _fx.glow((255, 140, 66), 1.7, tm, flicker=0.16,
                              seed=139, intensity=0.55),
                     layer=_fx.FX_LAYER)
        r.add_sprite((-18.2, G + 1.32, 8.55),
                     _fx.cig_smoke(tm, seed=139, drift=(0.10, -0.42),
                                   intensity=0.16, life_ms=3200),
                     layer=_fx.FX_LAYER)
        # floor spill (replaces the point lights lost to the static bake) -
        # must stay in step with _draw_platform_dressing
        if r.backend != "gl":            # GL: lamp pools (SET_POOLS)
            for lx in (-13.0, -9.0, 0.0, 9.0):
                r.add_sprite((lx, G + 0.055, 6.10),
                             _fx.window_glow((P.SODIUM), 3.0, 0.92, 0.36,
                                             tm, seed=151 + int(lx)),
                             layer=_fx.FX_LAYER)
                r.add_sprite((lx, G + 0.05, 3.55),
                             _fx.window_glow((P.SODIUM), 1.8, 0.54, 0.17,
                                             tm, seed=181 + int(lx)),
                             layer=_fx.FX_LAYER)
            for lx in (-6.0, 8.0):
                r.add_sprite((lx, G + 0.05, 7.0),
                             _fx.window_glow((P.SODIUM), 1.7, 0.55, 0.20,
                                             tm, seed=160 + int(lx)),
                             layer=_fx.FX_LAYER)
            r.add_sprite((10.9, G + 0.06, 3.2),
                         _fx.window_glow((P.SODIUM), 2.0, 0.66, 0.26, tm,
                                         seed=171),
                         layer=_fx.FX_LAYER)
        self._yard_sprites(r, tm)
        _w.snow3d(r, tm, seed=61, n=max(16, int(snow_n * _perf.detail())),
                  spread=22, height=16, speed=1.3)

    def _draw_train_door(self, r, t):
        tx = self._train_offset(t)
        closed = _smooth(DOORS_AT, DOORS_AT + 1.0, t)
        dx = TRAIN_DOOR_X + tx
        z = -2.83
        if closed < 0.98:
            # Warm vestibule doorway spill, physically dimming as the doors shut.
            r.add_sprite((dx, 1.9, z + 0.02),
                         _fx.window_glow((P.SODIUM), 1.15, 1.4, 0.24 * (1.0 - closed)),
                         layer=_fx.FX_LAYER)
        if t >= SHOT_AT - 1.0 and t < DEPART_AT + 2.5:
            # Train brake steam drifting under/by the carriage doorway.
            tm = t * 1000.0
            for si, sx in enumerate((dx - 0.9, dx - 2.2)):
                r.add_sprite((sx, 0.28, z + 0.30),
                             _smoke(tm, seed=310 + si, drift=(0.24, 0.16),
                                    intensity=0.22, life_ms=2600),
                             layer=_fx.FX_LAYER)
        if closed > 0.02:
            # two leaves meet at the seam; the last 20 cm lands with the clunk
            off = 0.72 * (1.0 - closed)
            for side in (-1, 1):
                cx = dx + side * (0.36 + off)
                _w.add(r, box(0.78, 1.62, 0.06, (46, 48, 54),
                              center=(cx, 1.85, z + 0.01)))
                _w.add(r, box(0.26, 0.32, 0.03, (P.SODIUM_PALE),
                              center=(cx, 2.32, z + 0.045), emissive=True))
                _w.add(r, box(0.04, 0.88, 0.05, (28, 30, 34),
                              center=(cx - side * 0.30, 1.62, z + 0.05)))
                _w.add(r, box(0.03, 0.30, 0.05, (130, 130, 134),
                              center=(cx - side * 0.31, 1.50, z + 0.06)))
        # grab rails either side of the opening
        if (closed <= 0.02 and abs(tx) < 1e-6 and hasattr(r, "add_packed")):
            # the pre-cut doorway never changes: pack its rails and step once
            rows = _cache.get("door_rows")
            if rows is None:
                from engine3d import Mesh
                m = Mesh()
                for side in (-1, 1):
                    m.add(box(0.035, 0.90, 0.035, (150, 150, 150),
                              center=(dx + side * 0.86, 1.55, z + 0.04)))
                m.add(box(1.1, 0.16, 0.55, (72, 70, 66),
                          center=(dx, 0.30, z + 0.42)))
                m.add(box(1.1, 0.42, 0.12, (44, 44, 48),
                          center=(dx, 0.12, z + 0.68)))
                rows = _cache["door_rows"] = _pack_mesh(r, m)
            r.add_packed(rows)
            return
        for side in (-1, 1):
            _w.add(r, box(0.035, 0.90, 0.035, (150, 150, 150),
                          center=(dx + side * 0.86, 1.55, z + 0.04)))
        # the step Volkov never reaches
        _w.add(r, box(1.1, 0.16, 0.55, (72, 70, 66),
                      center=(dx, 0.30, z + 0.42)))
        _w.add(r, box(1.1, 0.42, 0.12, (44, 44, 48),
                      center=(dx, 0.12, z + 0.68)))

    def _draw_entrances(self, r, t):
        """The Guard doors' leaves and the troop truck.  Both are pure
        functions of the clock and the roster, so stills and replays match."""
        tm = t * 1000.0
        for door, dx in DOOR_X.items():
            k = _door_open(self.guards, door, t)
            # Hinged on the left jamb, just proud of the lit opening.
            _add_hinged(r, "door_leaf", _door_leaf_mesh, k, dx - 0.51, 0.0, 8.88)
            G = _SLOT_GROUND
            if k > 0.02:
                # the hallway light pours out past him and onto the slab
                r.add_sprite((dx, G + 0.95, 8.86),
                             _fx.window_glow((P.SODIUM), 1.1, 1.7,
                                             0.30 * k),
                             layer=_fx.FX_LAYER)
                if r.backend != "gl":    # GL: hallway pool via _dynamic_pools
                    r.add_sprite((dx, G + 0.03, 8.1),
                                 _fx.window_glow((P.SODIUM), 1.6, 0.9,
                                                 0.22 * k),
                                 layer=_fx.FX_LAYER)

        # The truck: in from the yard behind the carriage, parked after.
        z = _truck_z(t)
        moving = TRUCK_START_T <= t < TRUCK_STOP_T
        bob = 0.025 * math.sin(t * 17.0) if moving else 0.006 * math.sin(t * 31.0)
        _add_moved(r, "truck_mesh", _truck_mesh, TRUCK_X, bob, z)
        # tailgate, hinged at the bed edge: up, then dropped to hang
        hz = z - TRUCK_HALF_L
        _add_hinged(r, "tailgate", _tailgate_mesh, _smooth(*TRUCK_GATE_T, t),
                    TRUCK_X, TRUCK_BED_Y + bob, hz)
        front = z + TRUCK_HALF_L + 0.08
        for side in (-1, 1):
            if side not in self.props.broken_headlights:
                _w.add(r, box(0.30, 0.20, 0.05, P.LAMP_WHITE,
                              center=(TRUCK_X + side * 0.72, 1.20 + bob, front),
                              emissive=True))
                r.add_sprite((TRUCK_X + side * 0.72, 1.20 + bob, front + 0.04),
                             _fx.glow((P.LAMP_WHITE), 0.62, tm,
                                      intensity=0.98),
                             layer=_fx.FX_LAYER)
            r.add_sprite((TRUCK_X + side * 0.95, 0.95 + bob, hz - 0.04),
                         _fx.glow((230, 50, 36), 0.22, tm, intensity=0.6),
                         layer=_fx.FX_LAYER)
        # Amber beacon on the canvas, so the crossing reads from the far end
        # of the platform; once parked, a work lamp over the tailgate lights
        # the drop.
        pulse = max(0.0, math.sin(t * 6.2)) ** 2
        r.add_sprite((TRUCK_X + 0.7, TRUCK_BED_Y + 1.72 + bob, hz + 0.45),
                     _fx.glow((P.SODIUM), 0.42, tm, intensity=0.35 + 0.6 * pulse),
                     layer=_fx.FX_LAYER)
        lamp = _smooth(TRUCK_STOP_T - 0.1, TRUCK_STOP_T + 0.15, t)
        # idling: exhaust curling up beside the cab
        r.add_sprite((TRUCK_X + 1.25, 0.55, z + TRUCK_HALF_L - 2.2),
                     _smoke(tm, seed=403, drift=(0.22, -0.35),
                            intensity=0.14, life_ms=2400),
                     layer=_fx.FX_LAYER)
        if lamp > 0.0:
            r.add_sprite((TRUCK_X, TRUCK_BED_Y + 1.55, hz - 0.12),
                         _fx.sodium_lamp(tm, seed=402, radius_m=0.8,
                                         intensity=0.62 * lamp),
                         layer=_fx.FX_LAYER)
            if r.backend != "gl":        # GL: parked-lamp pool
                r.add_sprite((TRUCK_X - 0.4, 0.03, hz - 1.3),
                             _fx.window_glow((P.SODIUM), 3.0, 2.2, 0.22 * lamp),
                             layer=_fx.FX_LAYER)
        # the beams through the snow ahead of the cab, and their pool; parked,
        # the beams point up the road behind the station and only the pool
        # can show past the tower
        if moving and len(self.props.broken_headlights) < 2:
            r.add_sprite((TRUCK_X, 1.0, front + 3.2),
                         _fx.haze((P.LAMP_WHITE), 3.2, tm, seed=401,
                                  intensity=0.20),
                         layer=_fx.FX_LAYER)
        if r.backend != "gl":            # GL: headlight pool, not a billboard
            r.add_sprite((TRUCK_X, 0.03, front + 4.0),
                         _fx.window_glow((P.SODIUM), 2.6, 3.4, 0.20),
                         layer=_fx.FX_LAYER)

    def _draw_yard_life(self, r, t):
        """After the departure: the torch Guards and the haze the carriage
        leaves hanging over its track."""
        if t < DEPART_AT or self.volkov_failed or self.dying:
            return
        tm = t * 1000.0
        # exhaust and kicked-up snow, thinning out as the train pulls away
        fade = 1.0 - _smooth(DEPART_AT + 7.0, DEPART_AT + 11.5, t)
        if fade > 0.0:
            for i, hx in enumerate((6.0, 11.0, 16.0, 21.0)):
                r.add_sprite((hx, 1.4, CARRIAGE_TRACK_Z),
                             _fx.haze((150, 160, 176), 2.6, tm, seed=420 + i,
                                      intensity=0.11 * fade * _smooth(
                                          DEPART_AT, DEPART_AT + 0.8 + 0.25 * i, t)),
                             layer=_fx.FX_LAYER)
        for i in range(len(_TORCH_GUARDS)):
            if t < DEPART_AT + _TORCH_GUARDS[i][2]:
                continue
            pose, pos, yaw, walking, (fx, fz) = _torch_guard_state(i, t)
            if not walking:
                # stopped: the torch sweeps the ballast ahead
                pose["head_y"] = 18.0 * math.sin((t - DEPART_AT) * 1.3 + i)
            joints = _w.actor(r, ("guard", "rifle"), pose, pos, yaw, int(tm),
                              seed=440 + i, amp=0.4, rifle_on=True, hd=True,
                              shadow=_shadow_for(pos[2]))
            # the same red IFF strobe the platform squad wears: these two are
            # the enemy, not more men in Biribel's borrowed uniform
            ch = joints.get("chest", (pos[0], pos[1] + 1.3, pos[2]))
            lamp = (ch[0], ch[1] + 0.20, ch[2])
            blink = math.sin((t - DEPART_AT) * 7.0 + 1.7 * i) > -0.3
            if blink:
                _w.add(r, box(0.09, 0.09, 0.09, (255, 40, 30), center=lamp,
                              emissive=True))
            r.add_sprite(lamp, _fx.glow(_guard_profile("rifle")["lamp"], 0.40, tm,
                                        flicker=0.08, seed=470 + i,
                                        intensity=1.0 if blink else 0.3),
                         layer=_fx.FX_LAYER)
            m = joints.get("muzzle")
            if m is None:
                continue
            r.add_sprite(m, _fx.glow((226, 236, 255), 0.62, tm, flicker=0.05,
                                     seed=450 + i, intensity=1.0),
                         layer=_fx.FX_LAYER)
            sweep = 0.0 if walking else 0.45 * math.sin((t - DEPART_AT) * 1.3 + i)
            cs, sn = math.cos(sweep), math.sin(sweep)
            dx, dz = fx * cs - fz * sn, fx * sn + fz * cs
            if r.backend != "gl":        # GL: flashlight pool, not a billboard
                r.add_sprite((pos[0] + dx * 3.2, 0.08, pos[2] + dz * 3.2),
                             _fx.window_glow((206, 222, 255), 2.2, 1.5, 0.34),
                             layer=_fx.FX_LAYER)
            r.add_sprite((pos[0] + dx * 1.6, 1.1, pos[2] + dz * 1.6),
                         _fx.haze((200, 214, 240), 1.3, tm, seed=460 + i,
                                  intensity=0.10),
                         layer=_fx.FX_LAYER)

    def _draw_volkov(self, r, t):
        if self.volkov_failed:
            pos = self.fail_pos or _volkov_at(SHOT_AT, self.volkov_delay)[0]
            fstate = self._fstate or _volkov_fail_state(
                self.fail_t, t, pos, self.fail_yaw, self.volkov_delay)
            pos, pose, yaw, _j = fstate
            _w.actor(r, "volkov", pose, pos, yaw, int(t * 1000),
                     seed=91, amp=0.0, rifle_on=False, expression="sad",
                     hd=True, wound=2 if self.fail_t >= 0.5 else 0,
                     shadow=_PLAT_SHADOW)
            return
        if t >= HIT_AT:
            vstate = self._vstate or _volkov_death_state(t, self.volkov_delay)
            pos, pose, yaw, _j = vstate
            d = t - HIT_AT
            expr = ("surprised" if d < 0.50 else
                    "worried" if d < 2.40 else
                    "sad" if d < 5.65 else "closed")
            _w.actor(r, "volkov", pose, pos, yaw, int(t * 1000),
                     seed=91, amp=0.0, rifle_on=False, expression=expr,
                     hd=True, wound=_wound_stage(d),
                     flags=_volkov_flags(d))
            return
        vt = t
        (x, y, z), mode, phase = _volkov_at(vt, self.volkov_delay)
        pose = _volkov_pose(mode, phase, vt)
        flinch_age = t - self.volkov_flinch_t
        flinch_k = _volkov_flinch_k(flinch_age)
        pose = _apply_volkov_pinned(
            pose, mode, vt, self.volkov_pin_k, flinch_k, motion=self._motion())
        (nx, _ny, nz), _m2, _p2 = _volkov_at(
            min(vt + 0.25, DURATION), self.volkov_delay)
        yaw = _w.yaw_to((x, 0.0, z), (nx, 0.0, nz)) if mode == "run" else \
            _w.yaw_to((x, 0.0, z), (TRAIN_DOOR_X, 0.0, -2.0))
        if mode == "cover" and self.volkov_pin_k > 0.05:
            yaw = _w.yaw_mix(yaw, yaw - 34.0, self.volkov_pin_k)
        if SHOT_AT + 0.85 <= vt < HIT_AT:
            expr = "smile"
        elif 0.0 <= flinch_age < 0.28:
            expr = "surprised"
        elif self.volkov_pin_k > 0.35:
            expr = "worried"
        else:
            expr = "neutral"
        _w.actor(r, "volkov", pose, (x, y, z), yaw, int(vt * 1000),
                 seed=91, amp=0.5, expression=expr, hd=True,
                 shadow=_shadow_for(z))
        if t > 8.0:
            r.add_sprite((x, y + 1.58, z),
                         _w.breath((x, y, z), t * 1000, seed=92, intensity=0.18),
                         layer=_fx.FX_LAYER)

    def _draw_guards(self, r, t):
        if t >= CUT_AT:
            return
        eye = self._eye()[0]
        for g in self.guards:
            if not g.get("active") or g.get("hidden"):
                continue
            x, y, z = g["pos"]
            yaw = _w.yaw_to((x, 0.0, z), (eye[0], 0.0, eye[2]))
            kind = g.get("kind", "rifle")
            key = ("guard", kind)
            prof = _guard_profile(kind)
            if g.get("alive"):
                rise = _smooth(g.get("spawn_t", -9.0),
                               g.get("spawn_t", -9.0) + 0.45, t)
                if g.get("moving"):
                    # The heavy is a trudge; the breacher/officer sprint.
                    rate = 4.2 if kind == "heavy" else (
                        9.0 if kind in ("rusher", "officer") else 7.0)
                    lean = 6 if kind == "heavy" else (
                        22 if kind in ("rusher", "officer") else 14)
                    pose = pose_run(t * rate + g["slot"] * 1.7, lean=lean)
                else:
                    pose = dict(POSES.get(prof.get("idle", "cover"),
                                          POSES["cover"]))
                    if int(g.get("burst_left", 0)) > 0:
                        pose = blend(pose, "aim", 0.72)
                    if rise < 1.0:
                        pose = blend("crouch", pose, rise)
                if g.get("flinch", 0.0) > 0 and kind != "marksman":
                    amp = 1.0 if kind != "heavy" else 0.45
                    pose = dict(pose, spine=pose.get("spine", 8) + 14 * amp,
                                head_p=pose.get("head_p", 6) + 10 * amp)
                # Face where he is going while he runs, at the player while he
                # holds or fires; the heading eases instead of snapping.
                face = yaw
                if g.get("moving") and int(g.get("burst_left", 0)) <= 0:
                    px, pz = g.get("_dp", (x, z))
                    if math.hypot(x - px, z - pz) > 1e-4:
                        g["_mv"] = _w.yaw_to((px, 0.0, pz), (x, 0.0, z))
                    face = g.get("_mv", yaw)
                g["_dp"] = (x, z)
                yaw = _w.yaw_mix(g.get("_yaw", face), face, 0.22)
                g["_yaw"] = yaw
                stag = max(0.0, 1.0 - (t - g.get("hit_t", -9.0)) / 0.32)
                if stag > 0.0 and g.get("hit_dir"):
                    amp = (0.5 if kind == "heavy" else 1.0) * stag
                    pose = dict(pose, spine=pose.get("spine", 8) - 12.0 * amp,
                                head_p=pose.get("head_p", 6) - 8.0 * amp)
                    bump = 0.10 * amp * math.sin(math.pi * (1.0 - stag))
                    x += g["hit_dir"][0] * bump
                    z += g["hit_dir"][1] * bump
                if not g.get("moving"):
                    tw, sp = pose.get("twist", 0.0), pose.get("spine", 0.0)
                    arms = _hold_cached(_w.hum(key, True), POSES["ready"],
                                        "rifle", "ready", key=key)
                    pose = dict(pose, **{k: arms[k] for k in _HOLD_KEYS if k in arms})
                    pose["rifle_p"] = arms.get("rifle_p", 0.0) + sp - POSES["ready"]["spine"]
                    pose["rifle_y"] = arms.get("rifle_y", 0.0) + tw
                joints = _w.actor(r, key, pose, (x, y, z), yaw,
                                  int(t * 1000), seed=100 + g["slot"],
                                  amp=0.4, rifle_on=True, hd=True,
                                  shadow=_shadow_for(z))
                # IFF strobe on the shoulder: the roster reads at distance
                # even when every silhouette is a dark shape in the snow.
                lamp = prof.get("lamp")
                if lamp:
                    r.add_sprite((x + 0.16, y + 1.52, z + 0.03),
                                 _fx.glow(lamp, 0.19, t * 1000.0,
                                          flicker=0.08, seed=210 + g["slot"],
                                          intensity=0.95),
                                 layer=_fx.FX_LAYER)
                if not g.get("entry") and 0.0 <= t - g.get("spawn_t", -9.0) < 0.5:
                    r.add_sprite((x, y + 0.18, z),
                                 _fx.dust_motes(int((t - g["spawn_t"]) * 1000.0),
                                                seed=300 + g["slot"], count=14,
                                                spread_m=(0.9, 0.7),
                                                col=(178, 190, 208)),
                                 layer=_fx.FX_LAYER)
                muzzle = joints.get("muzzle")
                if muzzle is not None:
                    # Telegraph: a brief glow before each scheduled burst and
                    # between the rounds of one, so the heavy/marksman read
                    # before they hit.
                    fire = g.get("fire") or ()
                    nf = int(g.get("next_fire", 0))
                    next_t = fire[nf] if nf < len(fire) else 1e9
                    telegraph = float(prof.get("telegraph", 0.25))
                    burst_due = (int(g.get("burst_left", 0)) > 0
                                 and g.get("burst_next", 1e9) - t <= 0.10)
                    if (0.0 <= next_t - t <= telegraph) or burst_due:
                        if kind == "marksman":
                            # Icy-cyan scope glint + thin laser sightline warning!
                            r.add_sprite(muzzle,
                                         _fx.glow((176, 228, 255), 0.42,
                                                  t * 1000, intensity=1.05),
                                         layer=_fx.FX_LAYER)
                            aim_pt = (eye[0], eye[1] - 0.15, eye[2])
                            r.add_line3d(muzzle, aim_pt, (124, 198, 246), 1,
                                         layer=5)
                        else:
                            r.add_sprite(muzzle,
                                         _fx.glow((255, 210, 150),
                                                  0.42 if kind == "heavy" else 0.34,
                                                  t * 1000, intensity=0.92),
                                         layer=_fx.FX_LAYER)
                    if t - g.get("last_shot_t", -9.0) < 0.055:
                        r.add_sprite(muzzle,
                                     _fx.flash(0, col=(255, 224, 166),
                                               radius_m=0.42 if kind == "heavy" else 0.30,
                                               dur_ms=60),
                                     layer=_fx.FX_LAYER)
            else:
                a = t - g.get("dead_t", -9.0)
                track = int(g.get("track", 0))
                # He falls where he stood, facing the way he was facing when
                # the round landed: the yaw no longer tracks the player.
                hum = _hum(key)
                dyaw0 = g.get("dead_yaw", yaw)
                if g.get("dead_land") is None:
                    g["dead_land"] = _guard_landing(hum, track, (x, y, z), dyaw0)
                pose, root, dyaw, floor = _guard_body(
                    hum, track, a, (x, y, z), dyaw0, g["dead_land"])
                try:
                    dj = r.add_humanoid(hum, pose, root, dyaw,
                                        rifle_on=False, shadow=_shadow_for(root[2]))
                except Exception:
                    dj = None
                pool = _smooth(0.40, 2.60, a)
                if pool > 0.0:
                    # under the chest, not the pelvis: that is where he bleeds
                    if dj is None:
                        _pl, dj, _r = hum.pose_world(pose, root, dyaw, rifle_on=False)
                    cx, cz = dj["chest"][0], dj["chest"][2]
                    wob = (1.0, 0.85, 1.12, 0.92, 1.15, 0.88, 1.06, 0.95)
                    _w.add(r, disc_xz(cx, cz, 0.08 + 0.26 * pool, floor + 0.010,
                                      (58, 8, 12), n=8,
                                      layer=3 if floor > 0.3 else 1, wobble=wob))

    def _draw_ucilev(self, r, t):
        """The signal-tower sniper, revealed in Shot 5 after the Turn."""
        c = t - SHOT_AT
        if not (CINE_SHOT4_END <= c < CINE_SHOT5_END):
            return

        vpos = _volkov_at(min(t, HIT_AT), self.volkov_delay)[0]
        target = (vpos[0], vpos[1] + 1.05, vpos[2])
        yaw = _w.yaw_to(TOWER_KNEE, target) + _UCILEV_YAW_OFF
        pose = dict(_ik.solve_rifle_hold(_hum("ucilev"), _UCILEV_KNEEL_AIM,
                                         TOWER_KNEE, yaw, target, look=False))
        # Cycle the bolt cleanly (outward elbow clearance, zero self-clash),
        # then withdraw into the dark behind the parapet.
        bolt = _bump(c, 15.45, 15.95, 16.45)
        if bolt > 0.0:
            pose["rsh_r"] = pose.get("rsh_r", 0.0) + 18.0 * bolt
            pose["rsh_p"] = pose.get("rsh_p", 0.0) - 14.0 * bolt
            pose["rel"] = pose.get("rel", 0.0) + 16.0 * bolt
            pose["twist"] = pose.get("twist", 0.0) - 8.0 * bolt
        withdraw = _smooth(16.55, CINE_SHOT5_END, c)
        pos = (TOWER_KNEE[0] + 0.30 * withdraw,
               TOWER_KNEE[1] - 0.14 * withdraw,
               TOWER_KNEE[2] + 0.95 * withdraw)
        if withdraw > 0.0:
            pose = blend(pose, POSES["crouch"], withdraw)

        joints = _w.actor(
            r, "ucilev", pose, pos, yaw + 35.0 * withdraw, int(t * 1000),
            seed=95,
            amp=0.0,
            rifle_on=True,
            hd=True,
            shadow=_PLAT_SHADOW,
        )
        # Subtle cold moonlight glint off the sniper optic before withdrawal
        if c < 16.55 and joints and joints.get("muzzle"):
            mz = joints["muzzle"]
            rh = joints.get("rhand", pos)
            opt = (rh[0] + (mz[0] - rh[0]) * 0.35,
                   rh[1] + (mz[1] - rh[1]) * 0.35 + 0.08,
                   rh[2] + (mz[2] - rh[2]) * 0.35)
            glint = 0.45 * (1.0 - _smooth(16.1, 16.55, c)) * (
                0.7 + 0.3 * math.sin(c * 9.0))
            if glint > 0.05:
                r.add_sprite(opt, _fx.glow((215, 232, 255), 0.24, t * 1000.0,
                                           intensity=glint),
                             layer=_fx.FX_LAYER)
        # Ejected brass sniper casing arcing out of the breech on the bolt pull
        if 15.72 <= c <= 16.50 and joints and joints.get("rhand"):
            u = c - 15.72
            o = joints["rhand"]
            bp = (o[0] + 0.18 + 1.15 * u,
                  o[1] + 0.12 + 1.45 * u - 4.9 * u * u,
                  o[2] - 0.28 - 0.55 * u)
            if bp[1] > 8.60:
                _w.add(r, box(0.022, 0.022, 0.075, (245, 212, 124),
                              center=bp, emissive=False))
                if u < 0.45:
                    r.add_sprite(bp, _fx.glow((255, 218, 128), 0.14, t * 1000.0,
                                              intensity=0.55 * (1.0 - u / 0.45)),
                                 layer=_fx.FX_LAYER)

    def _draw_biribel(self, r, t):
        if self.dying or self.volkov_failed or t < SHOT_AT:
            return
        c = t - SHOT_AT
        if c < BIRI_RUN_AT:
            return
        vstate = self._vstate or _volkov_death_state(t, self.volkov_delay)
        state = self._bstate or _biribel_catch_state(t, vstate)
        if state is None:
            return
        pos, yaw, pose = state
        expr = ("worried" if c < 3.40 else
                "angry" if c >= CINE_SHOT3_END + 0.45 else "sad")
        armed = c >= CINE_SHOT5_END
        _w.actor(r, ("biribel", OUTFIT_GUARD), pose, pos, yaw,
                 int(t * 1000), seed=93, amp=0.0, expression=expr,
                 hd=True, bloody=c >= 3.30,
                 rifle_on=armed,
                 flags=("rifle",) if armed else (),
                 shadow=_PLAT_SHADOW)

    @staticmethod
    def _vm_rot_pt(vx, vy, vz, cp, sp, cw, sw, ca, sa):
        """Gun space -> camera-basis offsets (pitch YZ, yaw XZ, cant XY)."""
        y1 = vy * cp + vz * sp
        z1 = -vy * sp + vz * cp
        x2 = vx * cw - z1 * sw
        z2 = vx * sw + z1 * cw
        lx = x2 * ca - y1 * sa
        ly = x2 * sa + y1 * ca
        return lx, ly, z2

    @staticmethod
    def _sub_mat(rx, ry, rz):
        """Local 3x3 rotation (9-tuple) matching _vm_box_rot (rz -> rx -> ry)."""
        from engine3d.core import m_mul, rot_z
        return m_mul(rot_y(ry), m_mul(rot_x(rx), rot_z(rz)))

    @staticmethod
    def _reload_kinematics(p, empty, mag_axis, mag_grip, bolt_pull):
        """Physical two-magazine reload: gun attitude, old/new mags & left hand."""
        ax, ay, az = mag_axis
        gx, gy, gz = mag_grip
        hx, hy, hz = _LHAND_HOME
        grip_off = (-0.020 - hx, gy - hy, gz - hz)
        pouch_off = (-0.12 - hx, -0.36 - hy, 0.02 - hz)
        bolt_off = (-0.056 - hx, 0.092 - hy, 0.172 - bolt_pull - hz)
        mouth = (ax * 0.145, ay * 0.145, az * 0.145)
        pouch_mag = (-0.11, -0.34, 0.02)

        # Gun attitude: pitch muzzle up & cant left-side-up so the flared
        # magwell, incoming fresh magazine, and left charging handle stay in view.
        u_in = _smooth(0.0, 0.16, p)
        u_out = 1.0 - _smooth(0.86 if empty else 0.76, 1.0, p)
        hold = u_in * u_out
        rack_k = _smooth(0.64, 0.72, p) * (1.0 - _smooth(0.86, 0.96, p)) if empty else 0.0
        slap = _bump(p, 0.56, 0.60, 0.68)
        bolt_kick = _bump(p, 0.83, 0.86, 0.93) if empty else 0.0

        gun_pose = dict(
            fwd=-0.045 * hold - 0.024 * bolt_kick,
            right=-0.048 * hold + 0.010 * rack_k,
            up=-0.028 * hold - 0.024 * slap + 0.010 * bolt_kick,
            yaw=20.0 * hold + 4.0 * rack_k,
            pitch=15.0 * hold - 4.0 * rack_k + 3.8 * slap - 2.5 * bolt_kick,
            cant=-25.0 * hold - 8.0 * rack_k - 4.0 * slap,
        )

        def _lerp3(a, b, u):
            return (a[0] + (b[0] - a[0]) * u,
                    a[1] + (b[1] - a[1]) * u,
                    a[2] + (b[2] - a[2]) * u)

        mags = []
        if empty:
            # 1) Old empty magazine drops free along the magwell under gravity.
            if p < 0.14:
                mags.append(((0.0, 0.0, 0.0), (0.0, 0.0, 0.0)))
            elif p < 0.38:
                u = clamp((p - 0.14) / 0.24, 0.0, 1.0)
                d = 0.03 * u + 0.54 * u * u
                mags.append(((ax * d, ay * d - 0.10 * u * u, az * d),
                             (26.0 * u * u, 0.0, -10.0 * u)))
            # 2) Fresh magazine drawn from pouch & driven straight into magwell.
            fm_off, fm_rot = None, (0.0, 0.0, 0.0)
            if 0.32 <= p < 0.50:
                u = _smooth(0.32, 0.50, p)
                fm_off = _lerp3(pouch_mag, mouth, u)
                fm_rot = _lerp3((-18.0, 14.0, 22.0), (0.0, 0.0, 0.0), u)
            elif 0.50 <= p < 0.58:
                u = _smooth(0.50, 0.58, p)
                fm_off = _lerp3(mouth, (0.0, 0.0, 0.0), u)
            elif p >= 0.58:
                fm_off = (0.0, 0.0, 0.0)
            if fm_off is not None:
                mags.append((fm_off, fm_rot))
            # Left hand: foregrip -> pouch -> carries fresh mag in -> seat tap
            # -> grabs & pulls left charging handle -> returns to foregrip.
            if p < 0.32:
                u = _smooth(0.04, 0.32, p)
                lh_off = _lerp3((0.0, 0.0, 0.0), pouch_off, u)
                lh_rot = _lerp3((0.0, 0.0, 0.0), (-20.0, 12.0, 24.0), u)
            elif p < 0.58:
                lh_off = (grip_off[0] + fm_off[0], grip_off[1] + fm_off[1], grip_off[2] + fm_off[2])
                lh_rot = (-15.0 + fm_rot[0], fm_rot[1], fm_rot[2])
            elif p < 0.64:
                tap = _bump(p, 0.58, 0.61, 0.64)
                lh_off = (grip_off[0], grip_off[1] - 0.03 * (1.0 - tap), grip_off[2] + 0.01)
                lh_rot = (-15.0, 0.0, 0.0)
            elif p < 0.74:
                u = _smooth(0.64, 0.74, p)
                lh_off = _lerp3((grip_off[0], grip_off[1] - 0.03, grip_off[2] + 0.01), bolt_off, u)
                lh_rot = _lerp3((-15.0, 0.0, 0.0), (6.0, -8.0, -32.0), u)
            elif p < 0.86:
                lh_off = bolt_off
                lh_rot = (6.0, -8.0, -32.0)
            else:
                u = _smooth(0.86, 0.99, p)
                lh_off = _lerp3(bolt_off, (0.0, 0.0, 0.0), u)
                lh_rot = _lerp3((6.0, -8.0, -32.0), (0.0, 0.0, 0.0), u)
        else:
            # Tactical reload: pull partial mag out with left hand -> stow in
            # pouch -> bring fresh mag up -> seat firmly -> return to foregrip.
            om_off, om_rot = None, (0.0, 0.0, 0.0)
            if p < 0.18:
                om_off = (0.0, 0.0, 0.0)
            elif p < 0.27:
                u = _smooth(0.18, 0.27, p)
                om_off = _lerp3((0.0, 0.0, 0.0), (ax * 0.16, ay * 0.16, az * 0.16), u)
            elif p < 0.35:
                u = _smooth(0.27, 0.35, p)
                om_off = _lerp3((ax * 0.16, ay * 0.16, az * 0.16), (-0.13, -0.42, 0.02), u)
                om_rot = _lerp3((0.0, 0.0, 0.0), (-14.0, 10.0, 24.0), u)
            if om_off is not None:
                mags.append((om_off, om_rot))

            fm_off, fm_rot = None, (0.0, 0.0, 0.0)
            if 0.36 <= p < 0.51:
                u = _smooth(0.36, 0.51, p)
                fm_off = _lerp3((-0.12, -0.36, 0.02), mouth, u)
                fm_rot = _lerp3((-18.0, 14.0, 22.0), (0.0, 0.0, 0.0), u)
            elif 0.51 <= p < 0.58:
                u = _smooth(0.51, 0.58, p)
                fm_off = _lerp3(mouth, (0.0, 0.0, 0.0), u)
            elif p >= 0.58:
                fm_off = (0.0, 0.0, 0.0)
            if fm_off is not None:
                mags.append((fm_off, fm_rot))

            if p < 0.18:
                u = _smooth(0.0, 0.18, p)
                lh_off = _lerp3((0.0, 0.0, 0.0), grip_off, u)
                lh_rot = _lerp3((0.0, 0.0, 0.0), (-15.0, 0.0, 0.0), u)
            elif p < 0.35:
                lh_off = (grip_off[0] + om_off[0], grip_off[1] + om_off[1], grip_off[2] + om_off[2])
                lh_rot = (-15.0 + om_rot[0], om_rot[1], om_rot[2])
            elif p < 0.36:
                lh_off = pouch_off
                lh_rot = (-20.0, 12.0, 24.0)
            elif p < 0.58:
                lh_off = (grip_off[0] + fm_off[0], grip_off[1] + fm_off[1], grip_off[2] + fm_off[2])
                lh_rot = (-15.0 + fm_rot[0], fm_rot[1], fm_rot[2])
            elif p < 0.65:
                tap = _bump(p, 0.58, 0.615, 0.65)
                lh_off = (grip_off[0], grip_off[1] - 0.03 * (1.0 - tap), grip_off[2] + 0.01)
                lh_rot = (-15.0, 0.0, 0.0)
            else:
                u = _smooth(0.65, 0.90, p)
                lh_off = _lerp3((grip_off[0], grip_off[1] - 0.03, grip_off[2] + 0.01),
                                (0.0, 0.0, 0.0), u)
                lh_rot = _lerp3((-15.0, 0.0, 0.0), (0.0, 0.0, 0.0), u)
        return gun_pose, mags, (lh_off, lh_rot)

    def _vm_setup(self):
        """Resolve the held-weapon frame (GL: K93D asset, software: K9).

        ADS blends the low-ready hold onto the sight axis: the gun's own
        sight point (from the GLB nodes) is placed on the eye ray, the mouse
        gain tightens with the zoom, and recoil is damped.
        """
        asset = None
        if getattr(_renderer(), "backend", "") == "gl":
            asset = _viewmodel_asset()
        p = self.reload_progress() if self.reloading else 1.0
        if asset is not None:
            (mesh, sight, muzzle, mag_mesh, glass_size, reticle,
             lhand_mesh, mag_axis, mag_grip) = asset
            bolt_shift = _VM_BOLT_SHIFT
            k = 1.0
        else:
            mesh = _vm_mesh(self.reloading, p)
            sight = (0.0, 0.135, 0.070)
            muzzle = (0.0, 0.035, VM_MUZZLE_Z)
            mag_mesh = None
            lhand_mesh = None
            mag_axis = (0.0, -0.963, 0.270)
            mag_grip = (0.0, -0.155, 0.130)
            bolt_shift = None
            glass_size = None
            reticle = None
            k = 0.92

        eye, yaw, pitch = self._eye()
        fwd = _forward(yaw, pitch)
        # NOTE: the renderer's camera right is the NEGATIVE of ``_right(yaw)``.
        # The viewmodel used ``_right`` directly, which put a right-handed
        # low-ready hold on the left of the screen with the muzzle converging
        # back across the crosshair - the biggest reason the gun read wrong.
        rgt = _right(yaw)
        rgt = (-rgt[0], -rgt[1], -rgt[2])
        up = (fwd[1] * rgt[2] - fwd[2] * rgt[1],
              fwd[2] * rgt[0] - fwd[0] * rgt[2],
              fwd[0] * rgt[1] - fwd[1] * rgt[0])

        a = 0.0 if self.reloading else self.ads
        # Breathing and recoil settle as the sight comes up.
        motion = self._motion() * (1.0 - 0.70 * a)
        breath_y = 0.008 * math.sin(self.t * 2.4) * motion
        breath_x = 0.005 * math.cos(self.t * 1.2) * motion
        kick_back = 0.085 * self.kick * (1.0 - 0.45 * a)
        kick_up = 0.030 * self.kick * (1.0 - 0.45 * a)

        bolt_rel = 0.0
        if self.reloading and self.reload_empty:
            if 0.74 <= p < 0.84:
                bolt_rel = 0.078 * _smooth(0.74, 0.84, p)
            elif 0.84 <= p < 0.89:
                bolt_rel = 0.078 * (1.0 - _smooth(0.84, 0.89, p))
        shot_age = self.t - self.last_fire
        bolt_fire = 0.0
        if 0.0 <= shot_age < 0.076:
            u_b = (shot_age - 0.016) / 0.060 if shot_age >= 0.016 else 0.0
            k_b = (0.65 + 0.35 * (shot_age / 0.016)) if shot_age < 0.016 else (1.0 - u_b) * (1.0 - u_b * 0.45)
            bolt_fire = 0.072 * k_b
        bolt_pull = max(bolt_fire, bolt_rel)

        if self.reloading:
            gp, mags, lhand = self._reload_kinematics(
                p, self.reload_empty, mag_axis, mag_grip, bolt_pull)
        else:
            gp = dict(fwd=0.0, right=0.0, up=0.0, yaw=0.0, pitch=0.0, cant=0.0)
            mags = [((0.0, 0.0, 0.0), (0.0, 0.0, 0.0))]
            lhand = ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0))

        cover_tuck = _smooth(0.45, 0.95, self.crouch)
        dip = gp["up"] + 0.11 * cover_tuck
        roll = gp["cant"] + 18.0 * cover_tuck

        sway_k = (1.0 - 0.65 * a) * self._motion()
        fwd_dist = 0.55 + (0.50 - 0.55) * a - kick_back + gp["fwd"] - 0.04 * cover_tuck
        right_off = 0.165 * (1.0 - a) + breath_x + gp["right"] - self.sway_x * sway_k
        sight_y = sight[1] * k
        up_off = (0.240 + (sight_y - 0.240) * a + dip - kick_up
                  + breath_y + self.sway_y * sway_k)

        origin = (
            eye[0] + fwd[0] * fwd_dist + rgt[0] * right_off - up[0] * up_off,
            eye[1] + fwd[1] * fwd_dist + rgt[1] * right_off - up[1] * up_off,
            eye[2] + fwd[2] * fwd_dist + rgt[2] * right_off - up[2] * up_off,
        )

        pitch_vm = math.radians(gp["pitch"] * (1.0 - a))
        yaw_vm = math.radians((10.0 + gp["yaw"]) * (1.0 - a))
        cant = math.radians((roll - 8.0) * (1.0 - a))
        cp, sp = math.cos(pitch_vm), math.sin(pitch_vm)
        cw, sw = math.cos(yaw_vm), math.sin(yaw_vm)
        ca, sa = math.cos(cant), math.sin(cant)

        lx, ly, mz = self._vm_rot_pt(
            muzzle[0] * k, muzzle[1] * k, muzzle[2] * k, cp, sp, cw, sw, ca, sa)
        muzzle_world = (origin[0] + rgt[0] * lx + up[0] * ly + fwd[0] * mz,
                        origin[1] + rgt[1] * lx + up[1] * ly + fwd[1] * mz,
                        origin[2] + rgt[2] * lx + up[2] * ly + fwd[2] * mz)
        slx, sly, sz = self._vm_rot_pt(
            sight[0] * k, sight[1] * k, sight[2] * k, cp, sp, cw, sw, ca, sa)
        sight_world = (origin[0] + rgt[0] * slx + up[0] * sly + fwd[0] * sz,
                       origin[1] + rgt[1] * slx + up[1] * sly + fwd[1] * sz,
                       origin[2] + rgt[2] * slx + up[2] * sly + fwd[2] * sz)
        return dict(mesh=mesh, mag_mesh=mag_mesh, lhand_mesh=lhand_mesh,
                    mag_grip=mag_grip, mags=mags, lhand=lhand,
                    k=k, bolt_shift=bolt_shift, bolt_pull=bolt_pull,
                    origin=origin, rgt=rgt, up=up, fwd=fwd,
                    pitch_vm=pitch_vm, yaw_vm=yaw_vm, cant=cant,
                    muzzle_world=muzzle_world,
                    sight_world=sight_world, reticle=reticle,
                    glass_size=glass_size)

    def _muzzle_world(self):
        """World-space muzzle tip for the current held pose (tracers/flash)."""
        return self._vm_setup()["muzzle_world"]

    def _vm_rows(self, r, s):
        """GL viewmodel rows: pack body, magazine, and left hand once, then
        transform positions and normals into the held frame per render."""
        import numpy as np
        mesh = s["mesh"]
        mag_mesh = s.get("mag_mesh")
        lhand_mesh = s.get("lhand_mesh")
        bshift = s.get("bolt_shift")
        ent = _cache.get("vm_rows")
        if ent is None or ent[0] is not mesh:
            def _pack_part(pm):
                if pm is None:
                    return None
                fs = [(i, c, l, d, None, e) for i, c, l, d, e in pm.faces]
                pr = r.pack(pm.verts, fs, tint=_VM_TINT)
                return (pr, pr[:, 0:3].copy(), pr[:, 6:9].copy())

            body_pack = _pack_part(mesh)
            mag_pack = _pack_part(mag_mesh)
            lh_pack = _pack_part(lhand_mesh)
            tri = []
            for idx, *_rest in mesh.faces:
                for j in range(1, len(idx) - 1):
                    tri.extend((idx[0], idx[j], idx[j + 1]))
            bsh = (np.asarray(bshift, dtype=np.float32)[tri]
                   if bshift is not None else None)
            ent = (mesh, body_pack, mag_pack, lh_pack, bsh)
            _cache["vm_rows"] = ent
        _m, body_pack, mag_pack, lh_pack, bsh = ent
        cp, sp = math.cos(s["pitch_vm"]), math.sin(s["pitch_vm"])
        cw, sw = math.cos(s["yaw_vm"]), math.sin(s["yaw_vm"])
        ca, sa = math.cos(s["cant"]), math.sin(s["cant"])
        r_pitch = np.array(((1.0, 0.0, 0.0), (0.0, cp, sp), (0.0, -sp, cp)))
        r_yaw = np.array(((cw, 0.0, -sw), (0.0, 1.0, 0.0), (sw, 0.0, cw)))
        r_cant = np.array(((ca, -sa, 0.0), (sa, ca, 0.0), (0.0, 0.0, 1.0)))
        loc = r_cant @ r_yaw @ r_pitch
        rot = np.array((s["rgt"], s["up"], s["fwd"])).T @ loc
        rot_k = (rot * s["k"]).T
        org = np.asarray(s["origin"])

        rows, pos, nrm = body_pack
        if bsh is not None and s["bolt_pull"]:
            pos = pos.copy()
            pos[:, 2] -= s["bolt_pull"] * bsh
        out = rows.copy()
        out[:, 0:3] = (pos @ rot_k) + org
        out[:, 6:9] = nrm @ rot.T
        chunks = [out]

        def _emit_sub(pack, piv, off, eul):
            pr, ppos, pnrm = pack
            sub = pr.copy()
            rx, ry, rz = eul
            if rx or ry or rz:
                sm = np.array(self._sub_mat(rx, ry, rz), dtype=np.float64).reshape(3, 3)
                pv = np.asarray(piv, dtype=np.float64)
                gp = ((ppos - pv) @ sm.T) + pv + np.asarray(off, dtype=np.float64)
                gn = pnrm @ sm.T
            else:
                gp = ppos + np.asarray(off, dtype=np.float64)
                gn = pnrm
            sub[:, 0:3] = (gp @ rot_k) + org
            sub[:, 6:9] = gn @ rot.T
            chunks.append(sub)

        if mag_pack is not None:
            mpiv = s["mag_grip"]
            for m_off, m_rot in s["mags"]:
                _emit_sub(mag_pack, mpiv, m_off, m_rot)
        if lh_pack is not None:
            lh_off, lh_rot = s["lhand"]
            _emit_sub(lh_pack, _LHAND_HOME, lh_off, lh_rot)
        return chunks[0] if len(chunks) == 1 else np.concatenate(chunks, axis=0)

    @staticmethod
    def _overlay_bounds(r, rows):
        """Screen box of the gun geometry for the overlay readback.  The
        reticle/flash are sprites and are drawn outside that box."""
        import numpy as np
        p = np.asarray(rows[:, 0:3], dtype=np.float64)
        if not len(p):
            return None
        rel = p - np.asarray(r.cam, dtype=np.float64)
        z = rel @ np.asarray(r.fwd, dtype=np.float64)
        if (z <= float(r.NEAR)).any():
            # a vertex at the lens: near-clipping can spread the polygon to
            # the frame edge, so the box cannot be trusted
            return None
        x = rel @ np.asarray(r.right, dtype=np.float64)
        y = rel @ np.asarray(r.up, dtype=np.float64)
        sx = r.w * 0.5 + x / z * r.focal
        sy = r.h * 0.5 - y / z * r.focal
        x0, y0 = int(sx.min()) - 4, int(sy.min()) - 4
        x1, y1 = int(sx.max()) + 5, int(sy.max()) + 5
        return x0, y0, x1 - x0, y1 - y0

    def _draw_viewmodel(self, r):
        s = self._vm_setup()
        mesh, k = s["mesh"], s["k"]
        origin, rgt, up, fwd = s["origin"], s["rgt"], s["up"], s["fwd"]
        cp, sp = math.cos(s["pitch_vm"]), math.sin(s["pitch_vm"])
        cw, sw = math.cos(s["yaw_vm"]), math.sin(s["yaw_vm"])
        ca, sa = math.cos(s["cant"]), math.sin(s["cant"])
        bshift, bpull = s.get("bolt_shift"), s.get("bolt_pull", 0.0)

        if hasattr(r, "add_packed"):
            rows = self._vm_rows(r, s)
            r.add_packed(rows)
            cover = self._vm_cover
            if (cover is not None and self._vm_cover_ads is not None
                    and abs(self.ads - self._vm_cover_ads) < 0.08
                    and not self.reloading and not self._vm_cover_reloading):
                # last frame's exact alpha box, grown for sway/recoil: the
                # projected gun AABB is 4-10x larger (near-plane vertices)
                bx, by, bw, bh = cover
                pad = max(48, int(bw * 0.25), int(bh * 0.25))
                bounds = (bx - pad, by - pad, bw + 2 * pad, bh + 2 * pad)
            else:
                bounds = self._overlay_bounds(r, rows)
            self._vm_overlay_bounds = bounds
            self._vm_cover_ads = self.ads
            self._vm_cover_reloading = self.reloading
        else:
            def _xform_mesh(pm, piv=None, off=(0.0, 0.0, 0.0), eul=(0.0, 0.0, 0.0),
                            bolt_s=None):
                rx, ry, rz = eul
                sm = self._sub_mat(rx, ry, rz) if (rx or ry or rz) else None
                ox, oy, oz = off
                verts = []
                for i, (vx, vy, vz) in enumerate(pm.verts):
                    if bolt_s is not None and bpull:
                        vz -= bpull * bolt_s[i]
                    if sm is not None and piv is not None:
                        rv = m_apply(sm, (vx - piv[0], vy - piv[1], vz - piv[2]))
                        vx, vy, vz = rv[0] + piv[0] + ox, rv[1] + piv[1] + oy, rv[2] + piv[2] + oz
                    else:
                        vx, vy, vz = vx + ox, vy + oy, vz + oz
                    lx, ly, lz = self._vm_rot_pt(
                        vx * k, vy * k, vz * k, cp, sp, cw, sw, ca, sa)
                    verts.append((origin[0] + rgt[0] * lx + up[0] * ly + fwd[0] * lz,
                                  origin[1] + rgt[1] * lx + up[1] * ly + fwd[1] * lz,
                                  origin[2] + rgt[2] * lx + up[2] * ly + fwd[2] * lz))
                faces = [(i, c, l, d, None, e) for i, c, l, d, e in pm.faces]
                r.add_dynamic(verts, faces, bias=0.0, tint=_VM_TINT)

            _xform_mesh(mesh, bolt_s=bshift)
            if s.get("mag_mesh") is not None:
                for m_off, m_rot in s["mags"]:
                    _xform_mesh(s["mag_mesh"], s["mag_grip"], m_off, m_rot)
            if s.get("lhand_mesh") is not None:
                lh_off, lh_rot = s["lhand"]
                _xform_mesh(s["lhand_mesh"], _LHAND_HOME, lh_off, lh_rot)

        # Holographic reticle: the imported optic has no glass pane (an opaque
        # teal slab read as a fake lens), so the asset's own projected ring is
        # drawn through the open housing and fades in with the sight picture.
        img, gsize = s["reticle"], s["glass_size"]
        alpha = int(255 * clamp((self.ads - 0.05) / 0.45, 0.0, 1.0))
        if img is not None and gsize is not None and alpha > 0:
            size_m = max(gsize) * 1.15

            def _reticle(surface, sx, sy, scale, z):
                px = max(3, int(size_m * scale))
                tile = pygame.transform.scale(img, (px, px))
                tile.set_alpha(alpha)
                surface.blit(tile, (int(sx - px * 0.5), int(sy - px * 0.5)))

            def _gl_reticle(sx, sy, scale, z):
                px = max(4, (int(size_m * scale) + 1) // 2 * 2)
                aq = max(8, min(255, (alpha // 8) * 8))
                hit = hudcache.get(("reticle_gl", px, aq))
                if hit is None:
                    tile = pygame.transform.scale(img, (px, px))
                    if aq < 255:
                        tile.fill((255, 255, 255, aq), special_flags=pygame.BLEND_RGBA_MULT)
                    hit = hudcache["reticle_gl", px, aq] = tile
                return (("k9_reticle", px, aq), hit, int(sx - px * 0.5), int(sy - px * 0.5), px, px, False),
            _reticle._gl_surf = _gl_reticle

            r.add_sprite(s["sight_world"], _reticle, layer=3)

        if self.t - self.flash_t < 0.055:
            r.add_sprite(s["muzzle_world"],
                         _fx.flash(int((self.t - self.flash_t) * 1000),
                                   col=(255, 224, 166),
                                   radius_m=0.38 * self._flash_scale(),
                                   dur_ms=65),
                         layer=_fx.FX_LAYER)
        if self.barrel_heat > 0.38:
            r.add_sprite(s["muzzle_world"],
                         _smoke(self.t * 1000.0, seed=509, drift=(0.06, -0.30),
                                intensity=0.14 * (self.barrel_heat - 0.35),
                                life_ms=1400),
                         layer=_fx.FX_LAYER)

    def _draw_fx(self, r, t):
        # Dual-layer glowing projectile bolts (warm outer trail + white-hot core)
        for t0, a, b, col in self.tracers:
            age = t - t0
            if age < 0.10:
                u0 = clamp(age / 0.10, 0.0, 0.85)
                u1 = clamp(u0 + 0.34, 0.0, 1.0)
                uc = clamp(u0 + 0.14, 0.0, u1)
                p0 = (a[0] + (b[0] - a[0]) * u0,
                      a[1] + (b[1] - a[1]) * u0,
                      a[2] + (b[2] - a[2]) * u0)
                pc = (a[0] + (b[0] - a[0]) * uc,
                      a[1] + (b[1] - a[1]) * uc,
                      a[2] + (b[2] - a[2]) * uc)
                p1 = (a[0] + (b[0] - a[0]) * u1,
                      a[1] + (b[1] - a[1]) * u1,
                      a[2] + (b[2] - a[2]) * u1)
                r.add_line3d(p0, p1, col, 2, layer=5)
                r.add_line3d(pc, p1, (255, 250, 236), 1, layer=5)
        for t0, pos, col in self.sparks:
            age = t - t0
            if age < 0.45:
                r.add_sprite(pos, _fx.sparks(17, int(age * 1000), col=col),
                             layer=_fx.FX_LAYER)
        for t0, pos, kind, _n in self.impacts:
            ms = int((t - t0) * 1000)
            seed = int(t0 * 97) & 0xFFF
            if kind == "flesh":
                r.add_sprite(pos, _blood_spray(seed, ms, ang=-1.57, n=16,
                                               dur_ms=520), layer=_fx.FX_LAYER)
                continue
            if kind == "metal":
                r.add_sprite(pos, _fx.sparks(seed, ms, col=(255, 206, 128), n=16,
                                             speed_m=3.4, dur_ms=480),
                             layer=_fx.FX_LAYER)
                if ms < 70:
                    r.add_sprite(pos, _fx.flash(ms, col=(255, 214, 150),
                                                radius_m=0.18, dur_ms=70),
                                 layer=_fx.FX_LAYER)
                continue
            col = (150, 112, 74) if kind == "wood" else (206, 214, 228)
            if kind == "wood":
                r.add_sprite(pos, _fx.sparks(seed, ms, col=(176, 136, 88), n=9,
                                             speed_m=2.2, dur_ms=420),
                             layer=_fx.FX_LAYER)
            r.add_sprite(pos, _fx.dust_motes(ms, seed=seed, count=10,
                                             spread_m=(0.30, 0.26), col=col),
                         layer=_fx.FX_LAYER)
        packed = hasattr(r, "add_packed")
        if packed:
            r.add_packed(self._packed_decals(r))
        else:
            for pos, n, kind, size in self.decals:
                _w.add(r, _decal_mesh(pos, n, kind, size))
        casings = []
        for b in self.brass:
            bp, air = _brass_pos(b, t)
            ph = int((t - b[0]) * 16.0) + b[3]
            if air:
                dims = ((0.014, 0.014, 0.045), (0.045, 0.014, 0.014),
                        (0.014, 0.045, 0.014))[ph % 3]
            else:
                dims = (0.045, 0.013, 0.014) if b[3] % 2 else (0.014, 0.013, 0.045)
            if packed:
                rows = _brass_rows(r, dims)
                if rows is not None:
                    rows = rows.copy()
                    rows[:, 0:3] += bp
                    casings.append(rows)
            else:
                _w.add(r, box(dims[0], dims[1], dims[2], _BRASS, center=bp))
        if casings:
            import numpy as np
            r.add_packed(np.concatenate(casings))

    def _packed_decals(self, r):
        """Every bullet scar as one GL chunk.  Scars never move, so each is
        packed once and the chunk is only rebuilt when the set changes."""
        if self._decal_sig != self.decals:
            import numpy as np
            fresh = {}
            for d in self.decals:
                if d not in fresh:
                    rows = self._decal_pack.get(d)
                    fresh[d] = rows if rows is not None else _pack_mesh(r, _decal_mesh(*d))
            chunks = [fresh[d] for d in self.decals if fresh[d] is not None]
            self._decal_pack = fresh
            self._decal_rows = np.concatenate(chunks) if chunks else None
            self._decal_sig = list(self.decals)
        return self._decal_rows

    def _draw_death_fx(self, r, t):
        """Contact shadow, ground puffs, stain and the last breath."""
        if self.volkov_failed:
            if not self.fail_pos:
                return
            d = self.fail_t
            fstate = self._fstate or _volkov_fail_state(
                d, t, self.fail_pos, self.fail_yaw, self.volkov_delay)
            pos, pose, yaw, joints = fstate
            failed = True
        elif t >= HIT_AT:
            vstate = self._vstate or _volkov_death_state(
                t, self.volkov_delay)
            pos, pose, yaw, joints = vstate
            d = t - HIT_AT
            failed = False
        else:
            return
        head, pelvis = joints["head"], joints["pelvis"]
        if d >= 0.45:
            for i, k in enumerate((0.20, 0.50, 0.80)):
                cx = head[0] + (pelvis[0] - head[0]) * k
                cz = head[2] + (pelvis[2] - head[2]) * k
                rad = 0.34 - 0.04 * abs(i - 1)
                _w.add(r, disc_xz(cx, cz, rad, _BALLAST_Y + 0.003,
                                  (32, 34, 40), n=10, layer=1))
        if not failed:
            self._draw_exit_gore(r, t, d, joints)
        if failed:
            if _DEATH_D <= d <= _DEATH_D + 0.40:
                r.add_sprite((pos[0], _BALLAST_Y + 0.10, pos[2]),
                             _fx.dust_motes(t * 1000.0, seed=78, count=14,
                                            spread_m=(0.7, 0.6),
                                            col=(198, 208, 224)),
                             layer=_fx.FX_LAYER)
            return
        if 0.42 <= d <= 0.90:
            for knee in _w.knees(_hum("volkov"), pose, pos, yaw).values():
                r.add_sprite((knee[0], knee[1] + 0.05, knee[2]),
                             _fx.dust_motes(t * 1000.0, seed=77, count=10,
                                            spread_m=(0.5, 0.4),
                                            col=(190, 200, 214)),
                             layer=_fx.FX_LAYER)
        if _DEATH_D <= d <= _DEATH_D + 0.45:
            r.add_sprite((pos[0], _BALLAST_Y + 0.10, pos[2]),
                         _fx.dust_motes(t * 1000.0, seed=78, count=14,
                                        spread_m=(0.7, 0.6),
                                        col=(198, 208, 224)),
                         layer=_fx.FX_LAYER)
        if d >= _DEATH_D:
            # Subtle dark oxblood pooling naturally in the snow/coat.
            grow = _smooth(_DEATH_D, _DEATH_D + 0.80, d) + \
                0.7 * _smooth(_DEATH_D, _DEATH_D + 7.0, d)
            rad = 0.11 + 0.13 * grow
            wob = (1.0, 0.82, 1.12, 0.9, 1.18, 0.86, 1.05, 0.94, 1.14, 0.88)
            _w.add(r, disc_xz(pos[0] + 0.05, pos[2] - 0.04, rad,
                              _BALLAST_Y + 0.012, (42, 7, 9), n=10,
                              layer=1, wobble=wob))
            _w.add(r, disc_xz(pos[0] + 0.03, pos[2] - 0.02, rad * 0.56,
                              _BALLAST_Y + 0.016, (24, 4, 6), n=10,
                              layer=1, wobble=wob[::-1]))
            self._draw_cigarette(r, t, d, head, pos)
        for (t0, _a), inten in zip(_BREATHS, (0.24, 0.14, 0.06)):
            if t0 + 0.1 <= d <= t0 + 1.2:
                r.add_sprite((head[0], head[1] + 0.05, head[2]),
                             _w.breath(head, t * 1000.0, seed=93,
                                       intensity=inten),
                             layer=_fx.FX_LAYER)
        if t >= SHOT_AT + 3.6 and t < SHOT_AT + CINE_SHOT5_END:
            bstate = self._bstate or _biribel_catch_state(
                t, (pos, pose, yaw, joints))
            if bstate is not None:
                bpos, byaw, bpose = bstate
                bj = _hum(("biribel", OUTFIT_GUARD)).pose_world(
                    bpose, bpos, byaw)[1]
                bh = bj["head"]
                r.add_sprite((bh[0], bh[1] + 0.04, bh[2]),
                             _w.breath(bh, t * 1000.0, seed=94,
                                       intensity=0.10),
                             layer=_fx.FX_LAYER)

    def _draw_exit_gore(self, r, t, d, joints):
        """High-velocity sniper impact: backlit exit mist, ballistic spray,
        spatter on the ballast, and subtle drag trail."""
        chest = joints["chest"]
        # Supersonic sniper tracer streak + tight crimson impact burst in slow-mo Shot 1
        if 0.0 <= d < 0.22:
            src = (TOWER_KNEE[0], TOWER_KNEE[1] + 0.24, TOWER_KNEE[2])
            dst = (chest[0], chest[1] + 0.06, chest[2])
            u0 = clamp(d / 0.14, 0.0, 0.72)
            p0 = (src[0] + (dst[0] - src[0]) * u0,
                  src[1] + (dst[1] - src[1]) * u0,
                  src[2] + (dst[2] - src[2]) * u0)
            r.add_line3d(p0, dst, (242, 246, 255), 3, layer=5)
            if d < 0.09:
                r.add_sprite(dst, _fx.flash(int(d * 1000.0),
                                            col=(255, 116, 78),
                                            radius_m=0.14, dur_ms=90),
                             layer=_fx.FX_LAYER)
        if 0.0 <= d < 0.90:
            r.add_sprite((chest[0], chest[1] + 0.05, chest[2]),
                         _blood_spray(5, d * 1000.0, ang=math.pi * 0.88,
                                      n=34, dur_ms=880),
                         layer=_fx.FX_LAYER)
            fade = 1.0 - _smooth(0.05, 0.45, d)
            if fade > 0.01:
                r.add_sprite((chest[0], chest[1] + 0.04, chest[2]),
                             _fx.glow((142, 18, 24), 0.56, t * 1000.0,
                                      intensity=0.52 * fade),
                             layer=_fx.FX_LAYER)
        # Ballast spatter thrown away from the signal tower
        for i in range(9):
            land = 0.14 + 0.28 * _drip(i, 3)
            if d < land:
                continue
            reach = 0.45 + 1.9 * _drip(i, 1)
            ang = math.atan2(-7.6, -6.7) + (_drip(i, 2) - 0.5) * 0.85
            sx = _SPRAY_O[0] + math.cos(ang) * reach
            sz = _SPRAY_O[1] + math.sin(ang) * reach * 0.52
            rad = (0.028 + 0.060 * _drip(i, 4)) * _smooth(land, land + 0.35, d)
            if rad > 0.006:
                wob = tuple(0.8 + 0.4 * _drip(i, 10 + k) for k in range(7))
                _w.add(r, disc_xz(sx, sz, rad, _BALLAST_Y + 0.006 + 0.0004 * i,
                                  (64, 8, 12), n=7, layer=1, wobble=wob))

    def _draw_cigarette(self, r, t, d, head, pos):
        """The cigarette that left his lips: a short fall, then a thread of
        smoke from the ember in the bloody snow."""
        if d < _CIG_D:
            return
        lip = (head[0] + 0.07, head[1] + 0.01, head[2] + 0.10)
        rest = (head[0] - 0.28, _BALLAST_Y + 0.012, head[2] + 0.02)
        k = clamp((d - _CIG_D) / 0.34, 0.0, 1.0)
        fall = k * k
        cp = (lip[0] + (rest[0] - lip[0]) * k,
              lip[1] + (rest[1] - lip[1]) * fall,
              lip[2] + (rest[2] - lip[2]) * k)
        m = box(0.012, 0.012, 0.075, (232, 228, 216), center=cp)
        m.add(box(0.0125, 0.0125, 0.014, (196, 140, 80),
                  center=(cp[0], cp[1], cp[2] - 0.040)))
        ember = box(0.0125, 0.0125, 0.012, (255, 120, 48),
                    center=(cp[0], cp[1], cp[2] + 0.040), emissive=True)
        m.add(ember)
        _w.add(r, m)
        if k >= 1.0:
            tip = (rest[0], rest[1] + 0.02, rest[2] + 0.04)
            r.add_sprite(tip, _fx.glow((255, 130, 56), 0.5, t * 1000.0,
                                       flicker=0.25, seed=141, intensity=0.55),
                         layer=_fx.FX_LAYER)
            r.add_sprite((tip[0], tip[1] + 0.05, tip[2]),
                         _smoke(t * 1000.0, seed=141,
                                drift=(0.10, -0.42), intensity=0.20,
                                life_ms=3600),
                         layer=_fx.FX_LAYER)

    # ── HUD ────────────────────────────────────────────────────────────
    def _draw_hud(self, surface, t):
        self._draw_objective(surface, t)
        vpos, _vm, _vp = _volkov_at(t, self.volkov_delay)
        v_prog = clamp((t - CONTROL_AT) / max(1.0, SHOT_AT - CONTROL_AT), 0.0, 1.0)
        self.props.draw_hud_extras(
            surface, _renderer(), t, vpos, self.volkov_pinned, v_prog,
            self.crouch, shot_at=SHOT_AT)
        self._draw_crosshair(surface, t)
        self._draw_vitals(surface)
        self._draw_damage_arcs(surface, t)
        self._draw_subtitle(surface, t)
        if t >= CONTROL_AT:
            from . import yard_hud as U
            ammo = int(getattr(STATE, "k9_ammo_in_mag", 0))
            mags = int(getattr(STATE, "k9_spare_mags", 0))
            if self.crouch > 0.60:
                U.prompt(surface, "IN COVER  -  RELEASE TO PEEK", key="C")
            elif not self.reloading and ammo <= 5 and mags > 0:
                U.prompt(surface, "RELOAD", key="R")
            elif (self._cover_hint_uses < 2
                  and 0.0 <= t - self._last_hurt_t < 2.6):
                U.prompt(surface, "TAKE COVER", key="C")
        base = 0.0
        if self.wounded:
            # a slow heartbeat: two beats, a rest
            ph = (t * 1.25) % 1.0
            beat = (math.exp(-((ph - 0.10) / 0.05) ** 2)
                    + 0.6 * math.exp(-((ph - 0.30) / 0.06) ** 2))
            base = 0.30 + 0.22 * beat
        hv = max(base, clamp(self.hurt / 0.34, 0.0, 1.0))
        if hv > 0.0:
            v = hurtvignette()
            v.set_alpha(int(255 * hv))
            surface.blit(v, (0, 0))

    def _draw_cine_overlay(self, surface, t):
        c = t - SHOT_AT
        bar = int(54 * _smooth(0.0, 0.45, c))
        if bar > 0:
            pygame.draw.rect(surface, (0, 0, 0), (0, 0, WIDTH, bar))
            pygame.draw.rect(surface, (0, 0, 0), (0, HEIGHT - bar, WIDTH, bar))

    def _draw_death_overlay(self, surface):
        d = self.death_t
        if d < 0.38:
            veil = pygame.Surface((WIDTH, HEIGHT))
            veil.fill((118, 10, 10))
            veil.set_alpha(int(150 * (1.0 - d / 0.38)))
            surface.blit(veil, (0, 0))
        red = hurtvignette()
        red.set_alpha(int(255 * clamp(1.0 - d / 1.4, 0.0, 1.0)))
        surface.blit(red, (0, 0))
        fade = clamp((d - 1.75) / 0.45, 0.0, 1.0) * 0.62
        if fade > 0:
            veil = pygame.Surface((WIDTH, HEIGHT))
            veil.fill((4, 3, 4))
            veil.set_alpha(int(255 * fade))
            surface.blit(veil, (0, 0))
        if d > 1.15:
            a = int(255 * clamp((d - 1.15) / 0.45, 0.0, 1.0))
            img = font_terminal_small.render("BIRIBEL DOWN", True, (196, 78, 62))
            img.set_alpha(a)
            surface.blit(img, ((WIDTH - img.get_width()) // 2, HEIGHT - 118))

    def _draw_fail_overlay(self, surface):
        d = self.fail_t
        if d < 0.42:
            veil = pygame.Surface((WIDTH, HEIGHT))
            veil.fill((96, 12, 12))
            veil.set_alpha(int(170 * (1.0 - d / 0.42)))
            surface.blit(veil, (0, 0))
        red = hurtvignette()
        red.set_alpha(int(235 * clamp(1.0 - d / 1.5, 0.0, 1.0)))
        surface.blit(red, (0, 0))
        fade = clamp((d - 1.10) / 0.70, 0.0, 1.0) * 0.55
        if fade > 0:
            veil = pygame.Surface((WIDTH, HEIGHT))
            veil.fill((5, 3, 3))
            veil.set_alpha(int(255 * fade))
            surface.blit(veil, (0, 0))
        if d > 0.30:
            a = int(255 * clamp((d - 0.30) / 0.35, 0.0, 1.0))
            img = font_terminal_small.render("VOLKOV IS DOWN", True,
                                             (204, 82, 64))
            img.set_alpha(a)
            surface.blit(img, ((WIDTH - img.get_width()) // 2, HEIGHT - 118))

    def _draw_objective(self, surface, t):
        from . import yard_hud as U
        if t >= SHOT_AT:
            return
        text = (
            "VOLKOV PINNED - CLEAR THE LANE"
            if self.volkov_pinned else
            "ESCORT VOLKOV TO THE TRAIN"
        )
        U.objective(surface, text, with_radio=False)

    def _draw_crosshair(self, surface, t):
        if t < CONTROL_AT or t >= CUT_AT:
            return
        from . import yard_hud as U
        hit_age = t - self.hit_mark
        if self.ads < 0.55:
            U.reticle(surface, int(3 * self.kick - 2 * self.ads))
        _hud.crosshair(surface, 7 + int(8 * self.kick), lines=False,
                       hit_age=hit_age, hit_kind=self.hit_kind,
                       reload_frac=self.reload_progress() if self.reloading else 0.0)

    def _draw_damage_arcs(self, surface, t):
        """Where the last hits came from: arcs around the crosshair."""
        _hud.damage_arcs(surface, self.dmg_marks, t, life=0.85)

    def _draw_vitals(self, surface):
        from . import yard_hud as U
        p = STATE.player
        hp = p.hp if p is not None else 0
        mx = p.max_hp if p is not None else 100
        ammo = getattr(STATE, "k9_ammo_in_mag", 0)
        size = getattr(STATE, "k9_mag_size", 30)
        mags = getattr(STATE, "k9_spare_mags", 0)
        U.weapon(surface, hp, mx, ammo, size, mags * size,
                 self.reload_t if self.reloading else 0.0,
                 self.reload_total)

    def _draw_subtitle(self, surface, t):
        start = end = who = text = None
        best = -1.0
        for s0, s1, spk, body in _LINES:
            if s0 <= t <= s1 and s0 >= best:
                start, end, who, text = s0, s1, spk, body
                best = s0
        live = None
        if text is not None:
            clock = int(t * 1000.0)
            live = {
                "start": int(start * 1000.0),
                "end": int(end * 1000.0),
                "text": text,
                "speaker": who,
                "body": text,
                "color": (212, 186, 140),
                "vo_ms": max(500, len(text) * 40),
                "priority": 0,
            }
        _radio_widget().draw(surface, live=live, allowed=True,
                             clock=int(t * 1000.0), anchor="upper_left",
                             minimal=True)


_scene = TrainScene()


# Module API ---------------------------------------------------------------
def begin(stage_resume=False):
    return _scene.begin(stage_resume)


def active():
    return _scene.active()


def update(keys=None, mouse=None):
    return _scene.update(keys, mouse)


def draw(surface):
    return _scene.draw(surface)


def handle_event(event):
    return _scene.handle_event(event)


def skip():
    return _scene.skip()


def force_finish(result="win"):
    return _scene.force_finish(result)


def result():
    return _scene.result()


def reset():
    return _scene.reset()


def prepare():
    return _scene.prepare()


def set_paused(paused):
    return _scene.set_paused(paused)


def fire_once():
    return _scene.fire_once()


def scene():
    return _scene
