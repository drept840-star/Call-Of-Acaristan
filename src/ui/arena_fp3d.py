"""First-person weapon viewmodels for 3D Multiplayer (FP toggle).

Thin multiplayer adapter over ``game.fpv3d`` / ``game.fpv_meshes`` so
Multiplayer and Story Mode share the exact same multi-part articulated hands,
moving weapon slides/mags/pumps, iron sights, K-9 holo reticle, inertial
springs, 3D muzzle flashes, and spinning ejected casings while preserving
every purchased Outfitter weapon finish and uniform palette.
"""
from core import appearance
from game import fpv3d as _fpv
from game import fpv_meshes as _meshes

_FALLBACK_CTL = _fpv.FPVController()


def clear_gl_cache():
    _meshes.clear_gl_cache()


def _finish_for(look, rig):
    from ui import mp3d
    norm = appearance.normalize(look)
    gk = mp3d.FINISH_BY_RIG.get(rig)
    return norm["finish"].get(gk) if gk else None


def compute_frame(eye, fwd, rgt, up, look, rig, *,
                  ads=0.0, kick=0.0, t=0.0, walk_speed=0.0, walk_phase=0.0,
                  reload_prog=0.0, reloading=False, swap_k=0.0,
                  wall_k=0.0, reduced_motion=False, controller=None):
    """Build world-space viewmodel transform, muzzle tip, and sight point."""
    rig = _fpv.normalize_rig(rig)
    arms = _meshes.mp_arms(look)
    finish = _finish_for(look, rig)
    if controller is None:
        ctl = _FALLBACK_CTL
        ctl.t = float(t)
        ctl._walk_speed = float(walk_speed)
        ctl._walk_phase = float(walk_phase)
        ctl._ads = float(ads)
        ctl._reloading = bool(reloading)
        ctl._reload_prog = float(reload_prog)
        ctl._reload_elapsed = None
        ctl._reload_n = None
        ctl._reload_dry = True
        ctl._swapping = swap_k > 0.01
        ctl._swap_u = 0.5 * swap_k
        ctl._wall_k = float(wall_k)
        ctl.rec_z = (0.065 if rig != "shotgun" else 0.095) * float(kick)
        ctl.rec_p = (6.5 if rig != "shotgun" else 11.0) * float(kick)
        ctl.slide_k = min(1.0, float(kick) * 1.35) if rig == "pistol" else 0.0
        ctl.bolt_k = min(1.0, float(kick) * 1.35) if rig in ("k9_smg", "os12") else 0.0
    else:
        ctl = controller
    return ctl.compute_frame(
        eye, fwd, rgt, up, arms, rig,
        finish=finish, ads=ads, reduced_motion=reduced_motion,
    )


def draw_viewmodel(r, frame, tm, *, flash_age=None, flash_seed=None,
                   scene_lights=(), ambient_tint=None):
    """Submit multi-part FP viewmodel, K-9 holo, 3D flash, and casings."""
    if flash_age is not None:
        frame = dict(frame, flash_age=flash_age,
                     flash_seed=frame.get("flash_seed", 0) if flash_seed is None else flash_seed)
    _fpv.draw_overlay(r, frame, tm, scene_lights=scene_lights,
                      ambient_tint=ambient_tint)
