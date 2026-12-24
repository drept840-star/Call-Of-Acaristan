"""Low-poly humanoid rig: boxes on a joint hierarchy, posed by angle dicts.

Pose keys (degrees unless noted) - anything missing falls back to NEUTRAL:
  spine, spine_r, twist      torso lean fwd / side lean / twist
  head_p, head_y             nod down / turn
  head_x                     lateral head shift (m, + = right): cheek welds
  lsh_p, lsh_r, lel          left shoulder raise fwd / out, elbow bend
  lsh_y                      left upper-arm roll (elbow swivel; engine3d.ik)
  rsh_p, rsh_r, rsh_y, rel   right ...
  lhip_p, lhip_r, lkn        left thigh raise fwd / out, knee bend
  rhip_p, rhip_r, rkn
  lank, rank                 ankle point (+ = toes away from the shin); lying
                             bodies need it or the heel props them off the floor
  body_p, body_r             whole-body pitch (+fwd, 90 = face down) / roll
  lift                       metres above auto ground contact (jumps/dives)
  rifle_p, rifle_y           rifle pitch (+ = muzzle down) / yaw vs body
"""
import math

from .core import (M_IDENT, Mesh, _orient_outward, box, lerp, m_apply, m_mul,
                   rot_x, rot_y, rot_z, v_add, v_cross, v_dot, v_len, v_norm, v_sub)


def _basis_xy(x_hint, y_vec):
    """Left-handed orthonormal 3x3 matrix from exact +Y and a +X hint."""
    yn = v_len(y_vec)
    Y = (y_vec[0] / yn, y_vec[1] / yn, y_vec[2] / yn) if yn > 1e-6 else (0.0, 1.0, 0.0)
    d = v_dot(x_hint, Y)
    xp = (x_hint[0] - Y[0] * d, x_hint[1] - Y[1] * d, x_hint[2] - Y[2] * d)
    xn = v_len(xp)
    if xn < 1e-5:
        alt = (0.0, 0.0, 1.0) if abs(Y[0]) > 0.9 else (1.0, 0.0, 0.0)
        d = v_dot(alt, Y)
        xp = (alt[0] - Y[0] * d, alt[1] - Y[1] * d, alt[2] - Y[2] * d)
        xn = v_len(xp) or 1.0
    X = (xp[0] / xn, xp[1] / xn, xp[2] / xn)
    Z = v_cross(X, Y)
    return (X[0], Y[0], Z[0], X[1], Y[1], Z[1], X[2], Y[2], Z[2])


def _col_x(M):
    return (M[0], M[3], M[6])


__all__ = ["NEUTRAL", "POSES", "EXPRESSIONS", "blend", "Humanoid", "rifle_mesh",
           "os12_mesh", "os12_mag_mesh", "shotgun_mesh", "shotgun_pump_mesh", "pose_run",
           "pose_drag", "pose_crawl", "SLOTS", "PART_FB", "solve_look", "mouth_flap"]

NEUTRAL = dict(spine=3, spine_r=0, twist=0, head_p=0, head_y=0, head_x=0.0,
               lsh_p=8, lsh_r=8, lel=12, rsh_p=8, rsh_r=8, rel=12, lsh_y=0, rsh_y=0,
               lhip_p=0, lhip_r=2, lkn=2, rhip_p=0, rhip_r=2, rkn=2,
               lank=0, rank=0, body_p=0, body_r=0, lift=0.0, rifle_p=60, rifle_y=0)

POSES = {
    "stand": dict(),
    "ready": dict(spine=6, lsh_p=48, lsh_r=6, lel=62, rsh_p=22, rsh_r=14, rel=58, rifle_p=28,
                  lhip_p=4, rhip_p=-3, lkn=6, rkn=4),
    "aim": dict(spine=8, head_p=6, lsh_p=78, lsh_r=4, lel=34, rsh_p=58, rsh_r=30, rel=88,
                rifle_p=2, lhip_p=8, rhip_p=-6, lkn=10, rkn=6),
    "radio": dict(spine=4, head_p=4, head_y=-12, lsh_p=40, lsh_r=60, lel=150,
                  rsh_p=22, rsh_r=14, rel=58, rifle_p=30),
    "talk_turn": dict(spine=5, head_y=-20, twist=-14, lsh_p=40, lsh_r=60, lel=148,
                      rsh_p=20, rsh_r=14, rel=56, rifle_p=32, lhip_p=4, rkn=6),
    "crouch": dict(spine=34, head_p=-18, lhip_p=96, lkn=128, rhip_p=84, rkn=132,
                   lsh_p=40, lel=70, rsh_p=30, rsh_r=16, rel=72, rifle_p=40),
    "cover": dict(spine=22, head_p=-6, lhip_p=104, lkn=140, rhip_p=-6, rkn=112, rhip_r=10,
                  lsh_p=34, lsh_r=12, lel=96, rsh_p=26, rsh_r=18, rel=88, rifle_p=70),
    "cover_tight": dict(spine=38, head_p=22, lhip_p=118, lkn=150, rhip_p=110, rkn=150,
                        lsh_p=70, lsh_r=6, lel=128, rsh_p=66, rsh_r=6, rel=130, rifle_p=70),
    "kneel": dict(spine=14, lhip_p=88, lkn=92, rhip_p=-8, rkn=104, lsh_p=34, lel=60,
                  rsh_p=26, rsh_r=14, rel=64, rifle_p=40),
    "kneel_over": dict(spine=52, head_p=24, lhip_p=96, lkn=100, rhip_p=-4, rkn=100,
                       lsh_p=74, lsh_r=10, lel=30, rsh_p=72, rsh_r=10, rel=30, rifle_p=90),
    "dive": dict(body_p=62, spine=10, lhip_p=-12, lkn=40, rhip_p=10, rkn=30, lsh_p=150,
                 lel=20, rsh_p=140, rel=30, lift=0.25, rifle_p=0),
    "prone": dict(body_p=88, spine=-6, head_p=-34, lhip_p=-4, lkn=6, rhip_p=4, rhip_r=12,
                  rkn=18, lsh_p=150, lsh_r=18, lel=70, rsh_p=140, rsh_r=24, rel=70, rifle_p=0),
    # Lying poses are solved so the torso rests on the floor: a bent elbow or
    # a heel under the body props it up and it reads as floating.
    "dead_back": dict(body_p=-88, body_r=4, spine=0, head_p=-4, head_y=20, lsh_p=-18,
                      lsh_r=62, lel=24, rsh_p=40, rsh_r=40, rel=50, lhip_p=10, lhip_r=10,
                      lkn=18, rhip_p=4, rhip_r=16, rkn=10),
    "dead_front": dict(body_p=89, spine=3, head_p=-26, head_y=70, lsh_p=-12, lsh_r=70, lel=44,
                       rsh_p=-20, rsh_r=24, rel=20, lhip_p=-6, lhip_r=12, lkn=30, rhip_p=4,
                       rhip_r=4, rkn=10),
    "dead_side": dict(body_p=12, body_r=84, spine=4, head_p=40, head_y=-30, lsh_p=6,
                      lsh_r=175, lel=30, rsh_p=90, rsh_r=6, rel=20, lhip_p=30, lhip_r=0,
                      lkn=80, rhip_p=30, rkn=60),
    "slump": dict(spine=70, head_p=40, lhip_p=96, lkn=150, rhip_p=96, rkn=150, lsh_p=10,
                  lsh_r=4, lel=20, rsh_p=8, rsh_r=6, rel=20, rifle_p=90),
    "reach_radio": dict(body_p=72, spine=-10, head_p=-40, lsh_p=170, lsh_r=10, lel=10,
                        rsh_p=95, rsh_r=40, rel=80, lhip_p=40, lkn=90, rhip_p=10, rkn=40,
                        rhip_r=14),
    "mayday": dict(body_p=66, spine=-14, head_p=-46, head_y=-18, lsh_p=110, lsh_r=70, lel=150,
                   rsh_p=150, rsh_r=20, rel=40, lhip_p=40, lkn=90, rhip_p=10, rkn=40,
                   rhip_r=14),
    "drag": dict(spine=40, head_p=-30, lsh_p=70, lsh_r=4, lel=20, rsh_p=70, rsh_r=4, rel=20,
                 lhip_p=60, lkn=90, rhip_p=40, rkn=70),
    "carried": dict(body_p=-70, spine=-12, head_p=-46, head_y=20, lsh_p=170, lsh_r=10, lel=4,
                    rsh_p=170, rsh_r=10, rel=6, lhip_p=6, lkn=14, rhip_p=-2, rkn=8),
}


# Face expressions (P11 step 8): parametric deltas over the neutral face
# built from each cast spec - brow lift/tilt, eye height, mouth width,
# corner curve (+ smile / - frown) and a resting mouth opening. Hosts add
# animated mouth_open on top while a character speaks (dialogue data).
EXPRESSIONS = {
    "neutral":   dict(brow_y=0.0, brow_tilt=0.0, eye_h=1.0, mouth_w=1.0,
                      mouth_curve=0.0, mouth_open=0.0),
    "smile":     dict(brow_y=0.002, brow_tilt=-7.0, eye_h=0.8, mouth_w=1.18,
                      mouth_curve=0.009, mouth_open=0.0),
    "grin":      dict(brow_y=0.003, brow_tilt=-8.0, eye_h=0.78, mouth_w=1.25,
                      mouth_curve=0.008, mouth_open=0.35),
    "angry":     dict(brow_y=-0.008, brow_tilt=22.0, eye_h=0.78, mouth_w=0.9,
                      mouth_curve=-0.005, mouth_open=0.0),
    "stern":     dict(brow_y=-0.004, brow_tilt=10.0, eye_h=0.9, mouth_w=0.92,
                      mouth_curve=-0.003, mouth_open=0.0),
    "sad":       dict(brow_y=0.004, brow_tilt=-13.0, eye_h=0.88, mouth_w=0.9,
                      mouth_curve=-0.006, mouth_open=0.0),
    "surprised": dict(brow_y=0.012, brow_tilt=-5.0, eye_h=1.3, mouth_w=0.8,
                      mouth_curve=0.0, mouth_open=0.55),
    "worried":   dict(brow_y=0.006, brow_tilt=-11.0, eye_h=1.05, mouth_w=0.95,
                      mouth_curve=-0.004, mouth_open=0.12),
    "closed":    dict(brow_y=0.0, brow_tilt=0.0, eye_h=0.12, mouth_w=0.95,
                      mouth_curve=-0.002, mouth_open=0.0),
}


def mouth_flap(t_ms: int, seed: int = 0) -> float:
    """Deterministic talking mouth opening 0..1 (closed-form, seeded)."""
    # Two unrelated syllable rates (about 4.3 and 2.7 Hz): slow enough to read
    # at 30 fps, and the pattern does not visibly repeat.
    a = t_ms + seed * 137
    v = math.sin(a * 0.027) * 0.5 + math.sin(a * 0.017 + 1.7) * 0.5
    return max(0.0, min(1.0, 0.35 + v * 0.75))


def solve_look(eye, target, body_yaw_deg: float):
    """Clamped head yaw/pitch (degrees) aiming the head at ``target``.

    Yaw clamps to +-38 deg, pitch to -14 (up) .. +30 (down); returns
    (head_y, head_p) pose values. Smoothing is the caller's job.
    """
    dx, dy, dz = (target[0] - eye[0], target[1] - eye[1], target[2] - eye[2])
    dist_xz = math.hypot(dx, dz)
    if dist_xz < 1e-6 and abs(dy) < 1e-6:
        return 0.0, 0.0
    want_yaw = math.degrees(math.atan2(dx, dz)) - body_yaw_deg
    want_yaw = (want_yaw + 180.0) % 360.0 - 180.0
    want_pitch = math.degrees(math.atan2(-dy, max(dist_xz, 1e-6)))
    return (max(-38.0, min(38.0, want_yaw)),
            max(-14.0, min(30.0, want_pitch)))


def blend(a, b, t):
    if isinstance(a, str):
        a = POSES[a]
    if isinstance(b, str):
        b = POSES[b]
    out = {}
    for k, d in NEUTRAL.items():
        out[k] = lerp(a.get(k, d), b.get(k, d), t)
    return out


def pose_run(phase, lean=16):
    """Gait cycle. ``lean`` doubles as intensity: ~4 is a walk, 16+ a run.

    Left leg swings forward while cos(phase) > 0 and is planted behind when
    sin(phase) < 0, so the knee folds on the forward swing, softens a little
    at heel strike, and the ankle points at toe-off. The torso twists
    against the hips and the head stays level.
    """
    s = math.sin(phase)
    c = math.cos(phase)
    r = max(0.0, min(1.0, (lean - 6.0) / 14.0))
    hip = 24.0 + 20.0 * r
    fold = 52.0 + 40.0 * r

    def leg(s, c):
        swing = max(0.0, c)
        knee = 5.0 + fold * swing ** 1.3 + (6.0 + 6.0 * r) * max(0.0, s) * max(0.0, -c)
        ankle = (14.0 + 6.0 * r) * max(0.0, -s) - 14.0 * max(0.0, s) * swing
        return hip * s + 6.0, knee, ankle

    lhip, lkn, lank = leg(s, c)
    rhip, rkn, rank = leg(-s, -c)
    arm = 22.0 + 16.0 * r
    elbow = 22.0 + 52.0 * r
    return dict(spine=lean, spine_r=1.8 * s, twist=-(4.0 + 4.0 * r) * s,
                head_p=-lean * 0.5, head_y=(2.0 + 2.0 * r) * s,
                lhip_p=lhip, rhip_p=rhip, lkn=lkn, rkn=rkn, lank=lank, rank=rank,
                lsh_p=-arm * s + 14, lel=elbow + 14 * max(0.0, -s), rsh_p=arm * s + 14,
                rel=elbow + 14 * max(0.0, s), lsh_r=8, rsh_r=12,
                lift=0.012 * r * abs(c), rifle_p=50)


def pose_drag(phase):
    s = math.sin(phase)
    return dict(spine=42, head_p=-34, lsh_p=72, lsh_r=6, lel=18, rsh_p=72, rsh_r=6, rel=18,
                lhip_p=62 + 16 * s, lkn=96 + 12 * s, rhip_p=50 - 16 * s, rkn=86 - 12 * s)


def pose_crawl(phase):
    s = math.sin(phase)
    return dict(body_p=86, spine=-6, head_p=-36, lsh_p=150 + 20 * s, lsh_r=24, lel=70 - 30 * s,
                rsh_p=150 - 20 * s, rsh_r=24, rel=70 + 30 * s, lhip_p=10 + 25 * s, lhip_r=18,
                lkn=40 + 30 * s, rhip_p=10 - 25 * s, rhip_r=18, rkn=40 - 30 * s, rifle_p=0)


def rifle_mesh(col=(26, 28, 30), scope=False, accent=(60, 62, 58)):
    from .core import Mesh
    m = Mesh()
    m.add(box(0.06, 0.09, 0.52, col, center=(0, 0, 0.14)))
    m.add(box(0.03, 0.03, 0.36, (18, 18, 20), center=(0, 0.015, 0.58)))
    m.add(box(0.055, 0.12, 0.24, accent, center=(0, -0.025, -0.22)))
    m.add(box(0.045, 0.15, 0.07, col, center=(0, -0.1, 0.16)))
    if scope:
        m.add(box(0.045, 0.055, 0.22, (14, 14, 16), center=(0, 0.08, 0.12)))
    return m


def os12_mag_mesh():
    """Detachable curved steel magazine for the OS-12, top lip at origin."""
    from .core import Mesh
    m = Mesh()
    steel = (40, 42, 45)
    m.add(box(0.032, 0.070, 0.070, steel), m=rot_x(-6), t=(0, 0.0, 0.0))
    m.add(box(0.032, 0.070, 0.068, steel), m=rot_x(-18), t=(0, -0.063, 0.017))
    m.add(box(0.032, 0.066, 0.064, steel), m=rot_x(-32), t=(0, -0.121, 0.045))
    return m


def os12_mesh(with_mag=True):
    """OS-12 'Tiss' (OTs-12): compact AKS-74U-pattern carbine - stubby barrel
    with a fat cylindrical muzzle can, slim dark handguard, AK receiver with a
    ribbed dust cover and rear-sight block, curved steel mag, polymer pistol
    grip and a side-folding skeleton stock (shown extended).
    Same frame as rifle_mesh(): +z = muzzle, origin = right hand."""
    from .core import Mesh
    m = Mesh()
    steel, dark, poly, wood = (40, 42, 45), (20, 21, 23), (30, 26, 22), (58, 40, 26)

    def ob(w, h, d, col, c, rx=0.0):
        m.add(box(w, h, d, col), m=rot_x(rx), t=c)

    # receiver + dust cover (ribbed) + rear trunnion
    ob(0.050, 0.075, 0.30, steel, (0, -0.005, 0.06))
    ob(0.046, 0.022, 0.27, dark, (0, 0.042, 0.05))
    for i in range(4):
        ob(0.048, 0.006, 0.012, steel, (0, 0.054, -0.04 + i * 0.05))
    ob(0.030, 0.030, 0.045, dark, (0, 0.050, 0.205))        # rear sight / hinge block
    ob(0.008, 0.016, 0.10, steel, (0.029, 0.010, 0.06))     # selector lever (right side)
    # handguard: lower polymer + upper gas-tube cover
    ob(0.056, 0.050, 0.15, poly, (0, -0.010, 0.29))
    ob(0.040, 0.026, 0.15, dark, (0, 0.034, 0.29))
    # front trunnion, short barrel, front sight, big muzzle can
    ob(0.034, 0.040, 0.040, steel, (0, 0.005, 0.385))
    ob(0.024, 0.024, 0.08, dark, (0, 0.005, 0.44))
    ob(0.012, 0.046, 0.014, dark, (0, 0.040, 0.405))
    ob(0.050, 0.050, 0.15, dark, (0, 0.005, 0.555))
    ob(0.056, 0.056, 0.020, steel, (0, 0.005, 0.49))
    ob(0.054, 0.054, 0.012, steel, (0, 0.005, 0.632))
    if with_mag:
        m.add(os12_mag_mesh(), t=(0, -0.075, 0.135))
    # trigger guard + pistol grip
    ob(0.012, 0.010, 0.08, dark, (0, -0.062, 0.045))
    ob(0.038, 0.115, 0.052, poly, (0, -0.095, -0.005), rx=16)
    # side-folding skeleton stock, extended
    ob(0.016, 0.016, 0.26, steel, (0, 0.022, -0.21))
    ob(0.016, 0.016, 0.27, steel, (0, -0.046, -0.215), rx=-9)
    ob(0.026, 0.135, 0.030, steel, (0, -0.020, -0.345))
    ob(0.030, 0.140, 0.012, dark, (0, -0.020, -0.362))
    return m


def shotgun_pump_mesh():
    """Sliding wooden pump fore-end of the Fallow 12, centred around z = 0.

    The gun's own ``shotgun_mesh`` bakes this part in at rest (z = 0.33); M7/M8
    draw the player's copy separately so it can rack (see ``rig``-side
    ``shotgun_mesh(with_pump=False)``)."""
    from .core import Mesh
    m = Mesh()
    wood, grain = (124, 77, 43), (77, 46, 28)
    m.add(box(0.066, 0.060, 0.18, wood), t=(0, 0.032, 0.0))
    for i in range(7):
        m.add(box(0.068, 0.062, 0.005, grain), t=(0, 0.032, -0.077 + i * 0.025))
    return m


def shotgun_mesh(with_pump=True):
    """Fallow 12, with a continuous walnut stock and octagonal steel tubes.

    +z is the muzzle; origin is the trigger hand, not the receiver centre.
    ``with_pump=False`` leaves the wooden fore-end out: the caller draws
    ``shotgun_pump_mesh()`` itself so the pump can slide.
    """
    from .core import Mesh
    m = Mesh()
    steel, dark = (70, 75, 82), (25, 28, 33)
    wood, grain = (124, 77, 43), (77, 46, 28)

    def ob(w, h, d, col, c):
        m.add(box(w, h, d, col), t=c)

    def tube(radius, z0, z1, y):
        for i in range(8):
            a, b = i * math.pi / 4, (i + 1) * math.pi / 4
            xa, ya = radius * math.cos(a), y + radius * math.sin(a)
            xb, yb = radius * math.cos(b), y + radius * math.sin(b)
            m.face([(xa, ya, z0), (xb, yb, z0), (xb, yb, z1), (xa, ya, z1)],
                   steel if i < 4 else dark, 2)
        # Recessed dark bore and a visible steel muzzle rim.
        ring = [(radius * math.cos(i * math.pi / 4),
                 y + radius * math.sin(i * math.pi / 4), z1) for i in range(8)]
        inner = [(x * 0.66, y + (yy - y) * 0.66, z1 + 0.001) for x, yy, _ in ring]
        for i in range(8):
            j = (i + 1) % 8
            m.face([ring[i], ring[j], inner[j], inner[i]], steel, 2, True)
        m.face(inner, (8, 9, 12), 2, True)

    ob(0.057, 0.075, 0.23, steel, (0, 0.065, 0.075))
    ob(0.003, 0.026, 0.095, dark, (0.030, 0.076, 0.09))
    ob(0.011, 0.012, 0.038, steel, (0.036, 0.052, 0.055))
    tube(0.017, 0.18, 0.70, 0.090)
    tube(0.014, 0.18, 0.57, 0.046)
    ob(0.038, 0.045, 0.015, dark, (0, 0.065, 0.54))
    ob(0.006, 0.009, 0.009, (206, 172, 95), (0, 0.112, 0.675))
    if with_pump:
        m.add(shotgun_pump_mesh(), t=(0, 0, 0.33))
    # Open trigger bow: two legs and a bottom, not a solid block.
    for z in (0.005, 0.079):
        ob(0.010, 0.033, 0.009, dark, (0, -0.005, z))
    ob(0.010, 0.008, 0.081, dark, (0, -0.025, 0.042))
    ob(0.008, 0.024, 0.008, steel, (0, 0.004, 0.040))
    # One continuous swept stock profile, wrist through to broad butt.
    profile = [(-0.015, 0.065), (-0.10, 0.092), (-0.37, 0.080),
               (-0.40, -0.090), (-0.29, -0.080), (-0.10, -0.025), (-0.04, -0.055)]
    for side in (-1, 1):
        m.face([(side * 0.027, y, z) for z, y in profile], wood, 2, True)
    for i, (z, y) in enumerate(profile):
        zz, yy = profile[(i + 1) % len(profile)]
        m.face([(-0.027, y, z), (0.027, y, z), (0.027, yy, zz), (-0.027, yy, zz)],
               grain if i > 2 else wood, 2, True)
    ob(0.060, 0.17, 0.022, dark, (0, -0.005, -0.40))
    return m


def cbox(w, h, d, col, center=(0.0, 0.0, 0.0), cols=None, bevel=0.02, skip=(),
         emissive=False, layer=2):
    """Box with its four vertical edges chamfered: an octagonal prism along y.

    Same side names as ``core.box`` (front = -z, back = +z, left = -x,
    right = +x, top, bottom) plus ``chamfer`` for the four bevel facets.  The
    bottom cap is exactly the box's bottom, so swapping a ``box`` for a
    ``cbox`` never moves a part's lowest vertex (ground contact is unchanged).
    """
    cx, cy, cz = center
    hx, hz = w / 2.0, d / 2.0
    b = max(0.0, min(bevel, hx * 0.9, hz * 0.9))
    cols = cols or {}
    y0, y1 = cy - h / 2.0, cy + h / 2.0
    prof = [(-hx + b, -hz), (hx - b, -hz), (hx, -hz + b), (hx, hz - b),
            (hx - b, hz), (-hx + b, hz), (-hx, hz - b), (-hx, -hz + b)]
    names = ("front", "chamfer", "right", "chamfer", "back", "chamfer",
             "left", "chamfer")
    m = Mesh()
    for i, name in enumerate(names):
        if name in skip:
            continue
        (xa, za), (xb, zb) = prof[i], prof[(i + 1) % 8]
        m.face([(cx + xa, y0, cz + za), (cx + xb, y0, cz + zb),
                (cx + xb, y1, cz + zb), (cx + xa, y1, cz + za)],
               cols.get(name, col), layer, False, emissive)
    if "top" not in skip:
        m.face([(cx + x, y1, cz + z) for x, z in prof],
               cols.get("top", col), layer, False, emissive)
    if "bottom" not in skip:
        m.face([(cx + x, y0, cz + z) for x, z in prof],
               cols.get("bottom", col), layer, False, emissive)
    return _orient_outward(m)


class Humanoid:
    """spec keys: skin hair jacket vest pants boots accent glove
    extras: ponytail stubble beanie pack helmet ghillie rifle (None|'rifle'|'os12'|'sniper')
            hair_style (crop|curly|slick|swept|mop/messy|shag|fringe|spiky|bald) brows ('thick') brow_t (1-5)
            bandana (head cloth w/ knot + tails) mask (lower-face cloth) armband glasses
            beret cap hat moustache beard eyes iris (adds sclera) ears scar cig
            head_w (head width scale)  scale (overall height, 1.0 = 258 2D units)
            detail ('hd': chamfered limbs, split coat panels, hands, boots, brow/cheek/chin)
            wound (1-3: exit wound on the chest + back entry, spreading stain)
            blood_hands (True: red glove/wrist)
            bulk (torso width)  vest=None -> tailored chest: shirt lapel tie buttons
            medal epaulets  long_coat coat_len  belt (None = no belt) buckle pouches
            satchel cuff  bracelets ((band, stud) colours).  casual: hoodie strings backpack straps sleeves('short')
            inner (open-shirt tee) print(('drip'|'stripe', col[, white])) plaid
            shorts (True: shorts + bare knees) socks sock_trim
            boots_h rips sole; hair_style also shag|fringe|spiky.
            cutscenes.cast3d builds these from figure_kit.SPECS."""

    def __init__(self, spec):
        self.spec = spec
        self._expression = str(spec.get("expression", "neutral"))
        self._mouth_open = float(spec.get("mouth_open", 0.0) or 0.0)
        self._parts = None
        self._rifle = None
        self._muzzle_z = 0.78
        if spec.get("rifle"):
            kind = spec["rifle"]
            if kind == "sniper":
                from .core import Mesh
                m = rifle_mesh(scope=True)
                m.add(box(0.03, 0.03, 0.55, (14, 14, 16), center=(0, 0.015, 0.95)))
                self._rifle = m
                self._muzzle_z = 0.78
            elif kind == "shotgun":
                self._rifle = shotgun_mesh()
                self._muzzle_z = 0.70
            else:
                self._rifle = os12_mesh() if kind == "os12" else rifle_mesh()
        self._build_parts()

    def _face_parts(self):
        """Face + face2 decal meshes for the current expression/mouth.

        Colours and features come from the cast spec; EXPRESSIONS deltas
        move brows/eyes/mouth (P11 step 8). Rebuilt by set_expression().
        """
        s = self.spec
        skin, hair = s["skin"], s["hair"]
        flat = ("front", "left", "right", "top", "bottom")
        exp = EXPRESSIONS.get(self._expression, EXPRESSIONS["neutral"])
        open_h = max(0.0, min(1.0, exp["mouth_open"] + self._mouth_open))
        eye = s.get("eyes", (22, 18, 16))
        # Face details are flat decals on the face plane (front side only, so
        # they cull from behind) drawn with a small depth bias. As full boxes
        # they tied with the skull in the painter sort and one eye would
        # vanish whenever the head turned.
        hw = s.get("head_w", 1.0)
        bt = s.get("brow_t")
        thick = s.get("brows") == "thick"
        brow = hair if (thick or bt) else mix(hair, skin, .3)
        if bt:
            bw, bh = 0.058, 0.008 + 0.0035 * bt
        else:
            bw, bh = (0.062, 0.024) if thick else (0.05, 0.014)
        face, face2 = [], []        # face2 = details on top (iris, glasses, scar...)
        eh = exp["eye_h"]
        if s.get("iris"):        # 2D-style eye: sclera + coloured iris
            for exx in (-0.048, 0.048):
                face.append(box(0.046, 0.026 * eh, 0.004, s.get("sclera", (222, 214, 196)),
                                center=(exx, 0.148, 0.122), skip=flat))
                face2 += [box(0.022, 0.026 * eh, 0.004, s["iris"], center=(exx, 0.148, 0.1235), skip=flat),
                          box(0.046, 0.007, 0.004, mix(skin, (0, 0, 0), .35),
                              center=(exx, 0.164, 0.1235), skip=flat)]
        else:
            face += [box(0.04, 0.03 * eh, 0.004, eye, center=(-0.048, 0.148, 0.122), skip=flat),
                     box(0.04, 0.03 * eh, 0.004, eye, center=(0.048, 0.148, 0.122), skip=flat)]
        brow_y = (0.185 if s.get("glasses") else 0.18) + exp["brow_y"]
        for bx in (-0.05, 0.05):
            bm = Mesh()
            bm.add(box(bw, bh, 0.004, brow, skip=flat),
                   m=rot_z(-exp["brow_tilt"] if bx < 0 else exp["brow_tilt"]),
                   t=(bx, brow_y, 0.122))
            face.append(bm)
        masked = s.get("mask") or s.get("balaclava")
        if not masked:
            mc = mix(skin, (60, 20, 20), .35)
            curve, mw = exp["mouth_curve"], 0.07 * exp["mouth_w"]
            if open_h > 0.001:
                # One dark silhouette hanging from the lip line. Lip segments
                # drawn over the opening read as a second mouth.
                dark = (61, 26, 22)
                tall = 0.010 + 0.027 * open_h
                wide = (0.067 - 0.008 * open_h) * exp["mouth_w"]
                face.append(box(wide, tall, 0.004, dark,
                                center=(0, 0.066 - tall / 2, 0.122), skip=flat))
                if curve:       # corners join the opening: up = smile, down = frown
                    for sx_ in (-1, 1):
                        face.append(box(0.010, 0.010, 0.004, dark,
                                        center=(sx_ * (wide / 2 + 0.004), 0.061 + min(curve, 0.005), 0.122),
                                        skip=flat))
            elif curve == 0.0:
                face.append(box(0.07, 0.014, 0.004, mc, center=(0, 0.06, 0.122), skip=flat))
            else:
                face.append(box(mw * 0.52, 0.011, 0.004, mc,
                                center=(0, 0.06, 0.122), skip=flat))
                for sx_ in (-1, 1):
                    face.append(box(mw * 0.3, 0.009, 0.004, mc,
                                    center=(sx_ * mw * 0.38, 0.06 + curve, 0.122),
                                    skip=flat))
        if s.get("glasses"):
            gc = s["glasses"]
            gz = 0.1248
            for gx in (-0.050, 0.050):
                face2 += [box(0.064, 0.011, 0.004, gc, center=(gx, 0.168, gz), skip=flat),
                         box(0.064, 0.011, 0.004, gc, center=(gx, 0.118, gz), skip=flat),
                         box(0.011, 0.056, 0.004, gc, center=(gx - 0.029, 0.143, gz), skip=flat),
                         box(0.011, 0.056, 0.004, gc, center=(gx + 0.029, 0.143, gz), skip=flat)]
            face2.append(box(0.044, 0.009, 0.004, gc, center=(0, 0.154, gz), skip=flat))
        if s.get("scar"):
            m = Mesh()
            m.add(box(0.01, 0.13, 0.004, mix(skin, (70, 30, 30), .4), skip=flat),
                  m=rot_z(-24), t=(0.045, 0.16, 0.1242))
            face2.append(m)
        if s.get("moustache"):
            mh = float(s.get("moustache_h", 0.022))
            face2.append(box(0.090, mh, 0.004, s["moustache"], center=(0, 0.078, 0.1245), skip=flat))
        if s.get("creases"):        # age: forehead line, nasolabial folds, eye bags
            # Soft, skin-toned creases: at cutscene resolution hard dark lines
            # read as a box drawn around the mouth, so keep them subtle.
            cc = mix(skin, s["creases"], .55)
            face2.append(box(0.09, 0.005, 0.004, cc, center=(0, 0.214, 0.1232), skip=flat))
            for sx_ in (-1, 1):
                m = Mesh()
                m.add(box(0.005, 0.034, 0.004, cc, skip=flat), m=rot_z(sx_ * -22),
                      t=(sx_ * 0.052, 0.094, 0.1232))
                face2.append(m)
                face2.append(box(0.03, 0.005, 0.004, mix(skin, cc, .6),
                                 center=(sx_ * 0.048, 0.13, 0.1232), skip=flat))
        if s.get("beard"):
            face.append(box(0.19, 0.1, 0.003, s["beard"], center=(0, 0.04, 0.1212), skip=flat))
        elif s.get("stubble") and not masked:
            # shadow along the jaw/chin only (a full rectangle read as a box
            # drawn around the mouth), and kept close to the skin tone
            st = mix(skin, hair, min(.3, s.get("stubble_t", .22)))
            face.append(box(0.17, 0.03, 0.003, st, center=(0, 0.022, 0.121), skip=flat))
            face.append(box(0.08, 0.016, 0.003, st, center=(0, 0.082, 0.121), skip=flat))
        if s.get("cig") and not s.get("cig_dropped"):
            # Held in the mouth corner and pointing forward/down, so it reads as
            # *in* the lips from the front instead of floating beside the cheek.
            # Clamped in the mouth *corner* (mouth line spans x=+-0.035 at
            # y=0.06), drooping 12 deg and yawed 18 deg outward - the old one
            # sat on the centre line right under the nose. Butt is buried in
            # the lip (z<0.12); positions are butt + dir * distance. It lives
            # in face2 so the depth bias keeps it in front of the skull box
            # (in 'head' the painter sort hid the paper in 3/4 views).
            m = Mesh()
            cm = m_mul(rot_y(18), rot_x(12))
            m.add(box(0.0145, 0.0145, 0.016, (196, 140, 80)), m=cm, t=(0.0364, 0.0563, 0.1254))
            m.add(box(0.0115, 0.0115, 0.056, (236, 232, 222)), m=cm, t=(0.0473, 0.0488, 0.1589))
            m.add(box(0.0135, 0.0135, 0.006, (120, 114, 108)), m=cm, t=(0.0567, 0.0424, 0.1878))
            m.add(box(0.014, 0.014, 0.006, (255, 120, 40), emissive=True), m=cm,
                  t=(0.0585, 0.0412, 0.1933))
            face2.append(m)
            face2.append(box(0.02, 0.016, 0.004, mix(skin, (60, 20, 20), .55),
                             center=(0.033, 0.058, 0.1236), skip=flat))
        if s.get("head_wound"):
            blood, clot = (88, 8, 12), (42, 4, 8)
            face2.append(box(0.068, 0.072, 0.005, blood, center=(0.025, 0.145, 0.124), skip=flat))
            face2.append(box(0.032, 0.036, 0.006, clot, center=(0.028, 0.148, 0.1246), skip=flat))
            for dx_, ln in ((0.005, 0.07), (0.030, 0.09), (0.052, 0.055)):
                face2.append(box(0.012, ln, 0.005, blood, center=(dx_, 0.105 - ln / 2, 0.124), skip=flat))
        return face, face2, masked

    @staticmethod
    def _flatten(meshes):
        verts, faces = [], []
        for m in meshes:
            base = len(verts)
            verts.extend(m.verts)
            for idx, col, layer, ds, em in m.faces:
                faces.append((tuple(i + base for i in idx), col, layer, ds, em))
        return verts, faces

    def set_expression(self, name=None, mouth_open=None) -> None:
        """Switch face expression / talking mouth (P11 step 8).

        Rebuilds only the face decal parts; body templates are untouched.
        The opening snaps to quarters: the GL backend keeps one mesh per step.
        """
        if name is not None:
            self._expression = str(name)
        if mouth_open is not None:
            self._mouth_open = round(max(0.0, min(1.0, float(mouth_open))) * 4) / 4
        face, face2, _masked = self._face_parts()
        self._parts["face"] = self._flatten(face)
        self._parts["face2"] = self._flatten(face2)
        self._uniq = None  # ground-contact cache follows the templates

    # mesh pieces in their joint frames ----------------------------------
    def _build_parts(self):
        s = self.spec
        self._scale = float(s.get("scale", 1.0))
        skin, hair = s["skin"], s["hair"]
        jac, vest, pants, boots = s["jacket"], s.get("vest"), s["pants"], s["boots"]
        suit = vest is None                      # tailored chest: no plate carrier
        if suit:
            vest = jac
        glove = s.get("glove") or skin
        acc = s.get("accent", vest)
        flat = ("front", "left", "right", "top", "bottom")   # decal: +z face only
        hd = s.get("detail") == "hd"

        def lb(w, h, d, col, center=(0.0, 0.0, 0.0), bv=0.03, **kw):
            """Limb/body block: chamfered in HD, the plain box otherwise."""
            if hd:
                return cbox(w, h, d, col, center=center, bevel=bv, **kw)
            return box(w, h, d, col, center=center, **kw)

        P = {}
        belt = s.get("belt", (20, 20, 22))
        P["pelvis"] = [lb(0.34, 0.18, 0.22, pants, center=(0, 0.0, 0), bv=0.03)]
        if belt:
            P["pelvis"].append(box(0.36, 0.05, 0.24, belt, center=(0, 0.07, 0)))
            if s.get("buckle"):
                P["pelvis"].append(box(0.05, 0.035, 0.01, s["buckle"], center=(0, 0.07, 0.123)))
        coat = s.get("long_coat")
        if coat:
            P["pelvis"].append(lb(0.37, 0.21, 0.25, coat, center=(0, 0.01, 0), bv=0.045))
            if hd:
                # flap pockets on the coat front + a slim cloth belt seam
                fl = mix(coat, (150, 168, 200), .10)
                for sx_ in (-1, 1):
                    P["pelvis"].append(box(0.10, 0.022, 0.012, fl, center=(sx_ * 0.1, -0.035, 0.128)))
                    P["pelvis"].append(box(0.09, 0.05, 0.006, mix(coat, (0, 0, 0), .22),
                                           center=(sx_ * 0.1, -0.065, 0.127)))
        if s.get("satchel"):
            sc_ = s["satchel"]
            P["pelvis"] += [box(0.07, 0.2, 0.24, sc_, center=(0.215, -0.04, 0.03)),
                            box(0.075, 0.07, 0.245, mix(sc_, (0, 0, 0), .25), center=(0.217, 0.03, 0.03))]
        if s.get("groin_wound"):
            P["pelvis"].append(box(0.16, 0.13, 0.010, (82, 8, 13), center=(0.0, -0.03, 0.112)))
            P["pelvis"].append(box(0.07, 0.08, 0.012, (40, 5, 9), center=(0.0, -0.04, 0.114)))
        nw = float(s.get("bulk", 0.9 if s.get("narrow") else 1.0))
        self._sh = 0.25 * nw
        # HD: the shoulder line catches the key light - a cooler, lighter top face
        sh_top = {"top": mix(jac, (150, 170, 205), .16)} if hd else None
        torso = [lb(0.40 * nw, 0.52, 0.24, jac, center=(0, 0.30, 0), bv=0.035, cols=sh_top)]
        if suit:
            torso.append(lb(0.42 * nw, 0.40, 0.28, jac, center=(0, 0.36, 0.0), bv=0.04,
                            cols=sh_top))
        else:
            torso.append(lb(0.44 * nw, 0.34, 0.30, vest, center=(0, 0.34, 0.0), bv=0.04,
                            cols={"back": vest}))
        if acc and not suit:
            torso.append(box(0.12, 0.08, 0.04, acc, center=(-0.1, 0.42, 0.16)))
        torso.append(box(0.11, 0.08, 0.11, skin, center=(0, 0.6, 0)))
        if hd and (suit or coat):
            # turned-up collar: a raised back panel and two front flaps
            cl = mix(jac, (150, 170, 205), .10)
            torso.append(box(0.24 * nw, 0.075, 0.07, cl, center=(0, 0.618, -0.085)))
            for sx_ in (-1, 1):
                cm_ = Mesh()
                cm_.add(box(0.05, 0.1, 0.06, cl), m=rot_z(sx_ * -14),
                        t=(sx_ * 0.085 * nw, 0.6, 0.07))
                torso.append(cm_)
        if s.get("pouches") and not suit:
            pc = mix(vest, (0, 0, 0), .3)
            for px_ in (-0.09, 0.0, 0.09):
                torso.append(box(0.075, 0.1, 0.04, pc, center=(px_ * nw, 0.24, 0.165)))
        if s.get("harness") and not suit:
            strap_c, bkl_c = s["harness"]
            for sx_ in (-1, 1):
                torso.append(box(0.054, 0.36, 0.312, strap_c, center=(sx_ * 0.115 * nw, 0.35, 0.0)))
            torso.append(box(0.27 * nw, 0.036, 0.314, strap_c, center=(0, 0.37, 0.0)))
            torso.append(box(0.048, 0.046, 0.016, bkl_c, center=(0, 0.37, 0.160)))
        if s.get("camo"):
            c1, c2 = s["camo"]
            for px_, py_, pw_, ph_, pz_ in (
                (-0.12 * nw, 0.44, 0.11, 0.12, 0.122),
                (0.11 * nw, 0.20, 0.13, 0.11, 0.122),
                (-0.08 * nw, 0.32, 0.12, 0.10, -0.122),
                (0.10 * nw, 0.45, 0.10, 0.09, -0.122),
            ):
                torso.append(box(pw_, ph_, 0.006, c1, center=(px_, py_, pz_)))
            torso.append(box(0.10, 0.10, 0.006, c2, center=(0.08 * nw, 0.18, 0.123)))
            torso.append(box(0.11, 0.09, 0.006, c2, center=(-0.09 * nw, 0.42, -0.123)))
        if s.get("epaulets"):
            for sx_ in (-1, 1):
                torso.append(box(0.085, 0.018, 0.1, s["epaulets"],
                                 center=(sx_ * 0.175 * nw, 0.562, 0)))
        if s.get("pack"):
            torso.append(box(0.30, 0.38, 0.15, s["pack"], center=(0, 0.34, -0.22)))
            torso.append(box(0.02, 0.55, 0.02, (20, 20, 20), center=(0.11, 0.78, -0.25)))
        if s.get("ghillie"):
            torso.append(box(0.5, 0.2, 0.34, s["ghillie"], center=(0, 0.5, 0)))
        if s.get("hoodie"):           # hood bunched around the back of the neck
            hc = mix(jac, (0, 0, 0), .15)
            torso.append(box(0.27 * nw, 0.1, 0.11, hc, center=(0, 0.6, -0.085)))
            for sx_ in (-1, 1):
                torso.append(box(0.06, 0.07, 0.17, hc, center=(sx_ * 0.1 * nw, 0.585, -0.02)))
            torso.append(box(0.42 * nw, 0.05, 0.25, mix(jac, (0, 0, 0), .22), center=(0, 0.065, 0)))
        if s.get("backpack"):
            bp = s["backpack"]
            torso += [box(0.30 * nw, 0.36, 0.13, bp, center=(0, 0.34, -0.19)),
                      box(0.24 * nw, 0.12, 0.05, mix(bp, (0, 0, 0), .25), center=(0, 0.24, -0.27))]
        if s.get("crew"):
            torso.append(box(0.135, 0.018, 0.135, mix(jac, (0, 0, 0), .32), center=(0, 0.566, 0)))
        if s.get("satchel"):
            torso.append(box(0.038, 0.014, 0.286, mix(s["satchel"], (0, 0, 0), .2),
                             center=(-0.145 * nw, 0.562, 0)))
        P["torso"] = torso
        # chest decals (shirt V, lapels, tie, buttons, medal, satchel strap) -
        # flat +z quads on the jacket front, drawn with a depth bias like the face
        # Three decal layers (separate parts, each with more depth bias) so the
        # software painter keeps shirt < lapels < tie even with the body turned.
        chest = ([], [], [])
        fz = 0.142 if suit else 0.152

        def deco(w, h, col, c, z, rz=0.0, lay=0):
            m = Mesh()
            m.add(box(w, h, 0.004, col, skip=flat), m=rot_z(rz), t=(c[0], c[1], z))
            chest[lay].append(m)

        if suit and (s.get("shirt") or s.get("lapel")):
            sh_c = s.get("shirt") or mix(jac, (255, 255, 255), .5)
            deco(0.12, 0.05, sh_c, (0, 0.535), fz)
            deco(0.08, 0.06, sh_c, (0, 0.48), fz)
            deco(0.04, 0.05, sh_c, (0, 0.425), fz)
            if s.get("lapel"):
                for sx_ in (-1, 1):
                    deco(0.04, 0.24, s["lapel"], (sx_ * 0.062, 0.46), fz + 0.0012, rz=sx_ * 20, lay=1)
            if s.get("tie"):
                deco(0.032, 0.2, s["tie"], (0, 0.43), fz + 0.0024, lay=2)
                deco(0.042, 0.03, mix(s["tie"], (0, 0, 0), .2), (0, 0.537), fz + 0.0036, lay=2)
        if s.get("buttons"):
            for by in ((0.3, 0.24, 0.18) if suit else (0.13,)):
                deco(0.02, 0.02, s["buttons"], (0, by), fz + 0.0012, lay=1)
        if s.get("medal"):
            deco(0.035, 0.045, s["medal"], (0.105 * nw, 0.45), fz + 0.0024, lay=2)
        if s.get("satchel"):
            sc_strap = mix(s["satchel"], (0, 0, 0), .15)
            deco(0.034, 0.5, sc_strap, (0.01, 0.33), fz + 0.0048, rz=38, lay=2)
            deco(0.040, 0.024, (156, 162, 170), (-0.02, 0.37), fz + 0.0056, rz=38, lay=2)
            m_sb = Mesh()
            m_sb.add(box(0.034, 0.5, 0.004, sc_strap,
                         skip=("back", "left", "right", "top", "bottom")),
                     m=rot_z(38), t=(0.01, 0.33, -(fz + 0.0048)))
            chest[2].append(m_sb)
        if s.get("plaid"):            # flannel check on the jacket front
            for py_ in (0.5, 0.4, 0.3, 0.2, 0.1):
                deco(0.43 * nw, 0.014, s["plaid"], (0, py_), fz)
            for px_ in (-0.15, -0.075, 0.075, 0.15):
                deco(0.014, 0.5, s["plaid"], (px_ * nw, 0.31), fz)
        if s.get("inner"):            # open shirt: tee panel down the middle
            deco(0.13, 0.5, s["inner"], (0, 0.31), fz + 0.0012, lay=1)
        if s.get("hoodie"):
            deco(0.25 * nw, 0.12, mix(jac, (0, 0, 0), .2), (0, 0.17), fz)
            deco(0.23 * nw, 0.10, jac, (0, 0.165), fz + 0.0012, lay=1)
            stc = s.get("strings", mix(jac, (255, 255, 255), .5))
            for sx_ in (-1, 1):
                deco(0.01, 0.12, stc, (sx_ * 0.03, 0.49), fz + 0.0024, lay=2)
        pr = s.get("print")
        if pr:
            kind, pc = pr[0], pr[1]
            if kind == "drip":
                w = 0.11 if s.get("inner") else 0.17
                deco(w, 0.03, pc, (0, 0.44), fz + 0.0024, lay=2)
                for dx_, ln in ((-.4, .05), (-.25, .08), (-.1, .035), (.05, .1), (.2, .045), (.35, .07)):
                    deco(0.011, ln, pc, (dx_ * w * 2, 0.425 - ln / 2), fz + 0.0024, lay=2)
            elif kind == "stripe":
                wc = pr[2] if len(pr) > 2 else (236, 236, 232)
                deco(0.2 * nw, 0.034, pc, (0, 0.33), fz + 0.0024, lay=2)
                deco(0.13 * nw, 0.008, wc, (0, 0.3), fz + 0.0024, lay=2)
                for i_ in range(3):
                    deco(0.009, 0.014 + i_ * 0.008, wc, (-0.012 + i_ * 0.012, 0.37 + i_ * 0.004), fz + 0.0024, lay=2)
        if s.get("straps"):
            for sx_ in (-1, 1):
                deco(0.034, 0.44, s["straps"], (sx_ * 0.095 * nw, 0.36), fz + 0.0036, rz=sx_ * 4, lay=2)
                deco(0.03, 0.02, (120, 120, 124), (sx_ * 0.097 * nw, 0.4), fz + 0.0048, lay=2)
        wound = int(s.get("wound") or 0)
        if wound:
            # Exit wound on the chest (+z, the face that ends up skyward once he
            # is down) and the entry on the back (-z).  Three discrete stages
            # (each its own cached rig template), so the stain can spread
            # without rebuilding anything per frame.
            blood, clot, wet = (82, 8, 13), (40, 5, 9), (112, 20, 22)

            def deco_back(w, h, col, c, z, lay=1):
                m_ = Mesh()
                m_.add(box(w, h, 0.004, col, skip=("back", "left", "right", "top", "bottom")),
                       t=(c[0], c[1], -z))
                chest[lay].append(m_)

            bz = fz + 0.0036
            if wound == 1:
                deco(0.07, 0.08, blood, (0.045, 0.40), bz, rz=12, lay=1)
                deco(0.032, 0.036, clot, (0.05, 0.395), bz + 0.0012, lay=2)
                deco(0.014, 0.014, wet, (-0.02, 0.33), bz + 0.0012, lay=2)
                deco_back(0.05, 0.05, blood, (-0.03, 0.45), bz, lay=1)
                deco_back(0.02, 0.02, clot, (-0.03, 0.45), bz + 0.0012, lay=2)
            elif wound == 2:
                deco(0.13, 0.17, blood, (0.04, 0.37), bz, rz=8, lay=1)
                deco(0.05, 0.06, clot, (0.05, 0.385), bz + 0.0012, lay=2)
                for dx_, ln in ((-0.02, 0.09), (0.05, 0.12), (0.11, 0.07)):
                    deco(0.016, ln, blood, (dx_, 0.28 - ln / 2), bz + 0.0012, lay=2)
                deco(0.022, 0.022, wet, (0.01, 0.40), bz + 0.0024, lay=2)
                deco_back(0.10, 0.11, blood, (-0.03, 0.44), bz, lay=1)
                deco_back(0.028, 0.028, clot, (-0.03, 0.45), bz + 0.0012, lay=2)
            else:
                deco(0.17, 0.23, blood, (0.03, 0.34), bz, rz=6, lay=1)
                deco(0.12, 0.15, mix(blood, clot, .35), (0.02, 0.20), bz + 0.0012, lay=1)
                deco(0.07, 0.08, clot, (0.05, 0.39), bz + 0.0024, lay=2)
                for dx_, ln in ((-0.06, 0.14), (0.0, 0.10), (0.08, 0.16), (0.13, 0.08)):
                    deco(0.018, ln, blood, (dx_, 0.14 - ln / 2), bz + 0.0024, lay=2)
                deco(0.026, 0.026, wet, (0.0, 0.42), bz + 0.0036, lay=2)
                deco_back(0.16, 0.19, blood, (-0.02, 0.40), bz, lay=1)
                deco_back(0.034, 0.034, clot, (-0.03, 0.45), bz + 0.0012, lay=2)
            if s.get("handprint"):
                # A bloody palm pressed on the coat beside the wound: palm, four
                # fingers fanned up, a thumb out to the side.
                hp = (150, 22, 24)
                hz = bz + 0.0052
                deco(0.07, 0.075, hp, (-0.075, 0.27), hz, rz=-14, lay=2)
                for i_, (fx_, fl_) in enumerate(((-0.105, 0.05), (-0.088, 0.062),
                                                 (-0.07, 0.066), (-0.052, 0.056))):
                    deco(0.013, fl_, hp, (fx_, 0.305 + fl_ / 2), hz, rz=-14 + (i_ - 1.5) * 8, lay=2)
                deco(0.014, 0.045, hp, (-0.035, 0.285), hz, rz=-60, lay=2)
        P["chest"], P["chest2"], P["chest3"] = chest
        face, face2, masked = self._face_parts()
        P["face"], P["face2"] = face, face2
        hw = s.get("head_w", 1.0)
        head = [box(0.20 * hw, 0.24, 0.22, skin, center=(0, 0.13, 0.01))]
        if not s.get("balaclava"):
            head.append(box(0.035, 0.06, 0.035, mix(skin, (0, 0, 0), .12), center=(0, 0.11, 0.13)))
        if s.get("ears") and not s.get("balaclava"):
            for sx_ in (-1, 1):
                head.append(box(0.024, 0.055, 0.045, mix(skin, (40, 10, 10), .12),
                                center=(sx_ * (0.1 * hw + 0.01), 0.135, 0.0)))
        if s.get("balaclava"):
            bc = s["balaclava"]
            bc_dk = mix(bc, (0, 0, 0), .26)
            bc_rib = mix(bc, (255, 255, 255), .08)
            head += [
                box(0.140, 0.075, 0.145, bc_dk, center=(0, -0.015, 0.005)),
                box(0.214 * hw, 0.122, 0.236, bc, center=(0, 0.068, 0.011)),
                box(0.095 * hw, 0.056, 0.018, bc_rib, center=(0, 0.082, 0.126)),
                box(0.216 * hw, 0.185, 0.186, bc, center=(0, 0.145, -0.016)),
                box(0.218 * hw, 0.086, 0.242, bc, center=(0, 0.228, 0.006)),
                box(0.018, 0.012, 0.246, bc_dk, center=(0, 0.272, 0.004)),
            ]
            for sx_ in (-1, 1):
                head.append(box(0.046 * hw, 0.054, 0.052, bc_dk, center=(sx_ * 0.086 * hw, 0.155, 0.106)))
        elif masked:
            head.append(box(0.208 * hw, 0.095, 0.228, masked, center=(0, 0.055, 0.012)))
        style = s.get("hair_style")
        H_ = []
        if s.get("beret"):
            bc_b = s["beret"]
            if s.get("beret_band") or s.get("beret_badge"):
                band_c = s.get("beret_band") or mix(bc_b, (0, 0, 0), .45)
                bm_ = Mesh()
                bm_.add(box(0.246 * hw, 0.062, 0.260, bc_b), m=rot_z(-10), t=(0.022 * hw, 0.276, -0.005))
                bm_.add(box(0.11 * hw, 0.050, 0.21, mix(bc_b, (0, 0, 0), .12)),
                        m=rot_z(-14), t=(0.084 * hw, 0.250, -0.008))
                H_.append(bm_)
                H_.append(box(0.220 * hw, 0.026, 0.242, band_c, center=(0, 0.238, 0.0)))
                if s.get("beret_badge"):
                    H_.append(box(0.032, 0.038, 0.014, s["beret_badge"],
                                  center=(-0.048 * hw, 0.268, 0.126)))
            else:
                H_.append(box(0.235 * hw, 0.06, 0.25, bc_b, center=(0.01, 0.272, -0.005)))
                H_.append(box(0.1, 0.05, 0.2, bc_b, center=(0.075 * hw, 0.25, -0.01)))
            H_.append(box(0.21 * hw, 0.13, 0.05, hair, center=(0, 0.16, -0.105)))
        elif s.get("bandana"):
            # cloth tied over the crown: forehead band, knot + two tails at the back
            bc = s["bandana"]
            dk = mix(bc, (0, 0, 0), .2)
            H_ += [box(0.228 * hw, 0.085, 0.252, bc, center=(0, 0.262, -0.004)),
                   box(0.214 * hw, 0.05, 0.236, bc, center=(0, 0.205, 0.0)),
                   box(0.21 * hw, 0.12, 0.05, hair, center=(0, 0.14, -0.105)),
                   box(0.06, 0.055, 0.05, dk, center=(0.03, 0.215, -0.13))]
            for rz, tx in ((14, 0.0), (-10, 0.055)):
                m = Mesh()
                m.add(box(0.045, 0.15, 0.016, dk), m=m_mul(rot_z(rz), rot_x(-18)),
                      t=(tx, 0.15, -0.15))
                H_.append(m)
        elif style in ("messy", "mop"):
            # thick, curly mop: volume on top, uneven tufts, a fringe falling over the brow
            H_.append(box(0.235 * hw, 0.085, 0.25, hair, center=(0, 0.27, -0.005)))
            H_.append(box(0.225 * hw, 0.2, 0.06, hair, center=(0, 0.17, -0.11)))
            for tx, ty, tz, tw in ((-0.07, 0.325, 0.03, 0.07), (0.02, 0.335, -0.02, 0.08),
                                   (0.08, 0.32, 0.05, 0.06), (-0.03, 0.33, 0.08, 0.06),
                                   (0.05, 0.315, -0.08, 0.07), (-0.09, 0.31, -0.06, 0.06)):
                H_.append(box(tw, 0.05, tw, hair, center=(tx * hw, ty, tz)))
            for fx, fh, fz_ in ((-0.07, 0.05, 0.118), (-0.02, 0.064, 0.124),
                                (0.035, 0.056, 0.121), (0.08, 0.04, 0.117)):
                H_.append(box(0.055, fh, 0.03, hair, center=(fx * hw, 0.262 - fh / 2, fz_)))
            for side in (-1, 1):
                H_.append(box(0.025, 0.12, 0.16, hair, center=(side * 0.112 * hw, 0.2, -0.02)))
        elif s.get("helmet"):
            H_.append(box(0.25, 0.11, 0.27, s["helmet"], center=(0, 0.26, 0)))
            if s.get("helmet_band"):
                H_.append(box(0.258, 0.026, 0.278, s["helmet_band"], center=(0, 0.224, -0.002)))
            if s.get("heavy_nvg"):
                hc = s["helmet"]
                shroud_c, arm_c, tube_c, nvg_lens = s["heavy_nvg"]
                H_ += [
                    box(0.268, 0.116, 0.286, hc, center=(0, 0.266, -0.004)),
                    box(0.272, 0.030, 0.072, mix(hc, (0, 0, 0), .26), center=(0, 0.214, 0.124)),
                    box(0.062, 0.054, 0.024, shroud_c, center=(0, 0.256, 0.146)),
                    box(0.096, 0.022, 0.056, arm_c, center=(0, 0.260, 0.174)),
                    box(0.092, 0.056, 0.034, shroud_c, center=(0, 0.248, -0.148)),
                ]
                for sx_ in (-1, 1):
                    H_ += [
                        box(0.030, 0.125, 0.148, mix(hc, (0, 0, 0), .18),
                            center=(sx_ * 0.128, 0.162, -0.015)),
                        box(0.034, 0.034, 0.074, tube_c, center=(sx_ * 0.034, 0.246, 0.188)),
                        box(0.022, 0.022, 0.006, nvg_lens, center=(sx_ * 0.034, 0.246, 0.226),
                            emissive=True),
                    ]
        elif s.get("beanie"):
            H_.append(box(0.225, 0.11, 0.245, s["beanie"], center=(0, 0.255, -0.005)))
        elif s.get("cap"):
            cc = s["cap"]
            if s.get("cap_band") or s.get("cap_badge"):
                band_c = s.get("cap_band") or mix(cc, (0, 0, 0), .42)
                visor = Mesh()
                visor.add(box(0.205 * hw, 0.016, 0.095, mix(cc, (0, 0, 0), .62)),
                          m=rot_x(10), t=(0, 0.226, 0.158))
                H_ += [box(0.248 * hw, 0.078, 0.268, cc, center=(0, 0.288, 0.0)),
                       box(0.222 * hw, 0.034, 0.242, band_c, center=(0, 0.242, 0.0)),
                       visor,
                       box(0.21 * hw, 0.13, 0.05, hair, center=(0, 0.16, -0.105))]
                if s.get("cap_badge"):
                    H_.append(box(0.036, 0.042, 0.014, s["cap_badge"], center=(0, 0.282, 0.136)))
            else:
                H_ += [box(0.235 * hw, 0.075, 0.26, cc, center=(0, 0.282, 0.0)),
                       box(0.218 * hw, 0.03, 0.236, mix(cc, (0, 0, 0), .35), center=(0, 0.24, 0.0)),
                       box(0.19 * hw, 0.014, 0.08, mix(cc, (0, 0, 0), .5), center=(0, 0.232, 0.15)),
                       box(0.21 * hw, 0.13, 0.05, hair, center=(0, 0.16, -0.105))]
        elif s.get("hat"):
            hc = s["hat"]
            H_ += [box(0.34 * hw, 0.016, 0.36, mix(hc, (0, 0, 0), .2), center=(0, 0.25, 0.0)),
                   box(0.22 * hw, 0.09, 0.24, hc, center=(0, 0.3, 0.0)),
                   box(0.21 * hw, 0.1, 0.05, hair, center=(0, 0.15, -0.105))]
        elif style == "shag":
            # messy brown mop with a heavy fringe swept to one side
            H_.append(box(0.232 * hw, 0.08, 0.252, hair, center=(0, 0.27, -0.004)))
            H_.append(box(0.222 * hw, 0.2, 0.06, hair, center=(0, 0.17, -0.11)))
            for tx, ty, tz, tw in ((-0.07, 0.318, 0.02, 0.07), (0.03, 0.326, -0.01, 0.08),
                                   (0.08, 0.31, 0.06, 0.06), (-0.04, 0.315, -0.08, 0.07)):
                H_.append(box(tw, 0.04, tw, hair, center=(tx * hw, ty, tz)))
            for fx, fh, rz in ((-0.07, 0.05, -18), (-0.025, 0.07, -22), (0.025, 0.075, -24), (0.07, 0.06, -20)):
                m = Mesh()
                m.add(box(0.06, fh, 0.03, hair), m=rot_z(rz), t=(fx * hw, 0.262 - fh / 2, 0.121))
                H_.append(m)
            for side in (-1, 1):
                H_.append(box(0.028, 0.14, 0.17, hair, center=(side * 0.113 * hw, 0.2, -0.02)))
        elif style == "fringe":
            # dense straight hair, full fringe cut just above the brows
            H_.append(box(0.23 * hw, 0.075, 0.25, hair, center=(0, 0.268, -0.004)))
            H_.append(box(0.222 * hw, 0.2, 0.06, hair, center=(0, 0.17, -0.11)))
            H_.append(box(0.216 * hw, 0.06, 0.03, hair, center=(0, 0.232, 0.121)))
            for side in (-1, 1):
                H_.append(box(0.028, 0.13, 0.19, hair, center=(side * 0.112 * hw, 0.205, -0.005)))
        elif style == "spiky":
            # short textured cut, tips pushed up
            H_.append(box(0.216 * hw, 0.06, 0.244, hair, center=(0, 0.258, -0.004)))
            H_.append(box(0.21 * hw, 0.16, 0.05, hair, center=(0, 0.17, -0.106)))
            for tx, tz, th in ((-0.07, 0.08, 0.05), (0.0, 0.09, 0.06), (0.07, 0.07, 0.045),
                               (-0.05, 0.0, 0.055), (0.04, 0.0, 0.05), (-0.02, -0.08, 0.04), (0.06, -0.08, 0.04)):
                m = Mesh()
                m.add(box(0.035, th, 0.035, hair), m=rot_x(18), t=(tx * hw, 0.285 + th / 2 - 0.01, tz))
                H_.append(m)
            for side in (-1, 1):
                H_.append(box(0.02, 0.07, 0.13, hair, center=(side * 0.106 * hw, 0.22, -0.03)))
        elif style == "curly":
            # short tight curls: low cap with a scatter of small tufts
            H_.append(box(0.218 * hw, 0.06, 0.244, hair, center=(0, 0.258, -0.004)))
            H_.append(box(0.214 * hw, 0.17, 0.05, hair, center=(0, 0.17, -0.106)))
            for tx, tz in ((-0.07, 0.07), (0.0, 0.085), (0.065, 0.06), (-0.05, -0.02),
                           (0.04, -0.03), (-0.01, -0.08), (0.07, -0.08)):
                H_.append(box(0.05, 0.035, 0.05, hair, center=(tx * hw, 0.295, tz)))
            for side in (-1, 1):
                H_.append(box(0.02, 0.08, 0.13, hair, center=(side * 0.106 * hw, 0.215, -0.03)))
        elif style == "slick":
            # combed straight back: flat glossy top, longer at the nape
            hl = mix(hair, (200, 200, 210), .22)
            H_.append(box(0.214 * hw, 0.055, 0.25, hair, center=(0, 0.258, -0.01), cols={"top": hl}))
            H_.append(box(0.212 * hw, 0.22, 0.055, hair, center=(0, 0.15, -0.108)))
            H_.append(box(0.2 * hw, 0.035, 0.03, hair, center=(0, 0.245, 0.11)))
            for side in (-1, 1):
                H_.append(box(0.02, 0.09, 0.15, hair, center=(side * 0.106 * hw, 0.21, -0.035)))
        elif style == "swept":
            # side-parted, swept up at the front (statesman)
            H_.append(box(0.218 * hw, 0.065, 0.246, hair, center=(0, 0.262, -0.004)))
            H_.append(box(0.212 * hw, 0.18, 0.05, hair, center=(0, 0.17, -0.106)))
            m = Mesh()
            m.add(box(0.15 * hw, 0.05, 0.1, hair), m=rot_x(-12), t=(0.025 * hw, 0.295, 0.07))
            H_.append(m)
            H_.append(box(0.06 * hw, 0.04, 0.2, hair, center=(-0.08 * hw, 0.285, 0.0)))
            for side in (-1, 1):
                H_.append(box(0.018, 0.07, 0.13, hair, center=(side * 0.106 * hw, 0.22, -0.03)))
        elif style == "bald":
            for side in (-1, 1):
                H_.append(box(0.02, 0.07, 0.14, hair, center=(side * 0.106 * hw, 0.17, -0.04)))
            H_.append(box(0.21 * hw, 0.09, 0.04, hair, center=(0, 0.14, -0.103)))
        else:
            H_.append(box(0.215 * hw, 0.07, 0.24, hair, center=(0, 0.255, -0.005)))
            H_.append(box(0.21 * hw, 0.17, 0.05, hair, center=(0, 0.17, -0.105)))
        if style != "bald" and not s.get("hood"):
            # nape: the back-hair blocks stop ~0.085 up a skull that starts at
            # 0.01, which read as a wide skin band from behind (M5 gauntlet N08).
            # A short faded layer brings the hairline down to the neck.
            H_.append(box(0.198 * hw, 0.06, 0.03, mix(hair, skin, .3), center=(0, 0.062, -0.1)))
        head += H_
        if s.get("ponytail"):
            head.append(box(0.07, 0.24, 0.07, hair, center=(0, 0.1, -0.16)))
            head.append(box(0.03, 0.16, 0.16, hair, center=(-0.108, 0.17, -0.02)))
            head.append(box(0.03, 0.16, 0.16, hair, center=(0.108, 0.17, -0.02)))
        if s.get("hood"):
            head.append(box(0.25, 0.3, 0.27, s["hood"], center=(0, 0.15, -0.02),
                            cols={"back": (10, 10, 10)}))
        if hd and not s.get("hood") and not masked:
            # Face planes the side key can model: brow ridge and chin, both a
            # hair off the decal plane (the decals carry a depth bias).  The
            # raised cheekbone boxes read as pale bumps on close-up faces,
            # so the cheeks stay flush.
            sk_d = mix(skin, (0, 0, 0), .16)
            head.append(box(0.176 * hw, 0.02, 0.028, sk_d, center=(0, 0.206, 0.124)))
            head.append(box(0.074 * hw, 0.03, 0.026, mix(skin, (0, 0, 0), .06),
                            center=(0, 0.028, 0.122)))
        if s.get("head_wound"):
            head.append(box(0.11, 0.12, 0.014, (76, 8, 12), center=(-0.01, 0.15, -0.126)))
            head.append(box(0.05, 0.06, 0.016, (38, 4, 8), center=(-0.01, 0.15, -0.128)))
        if s.get("glasses"):
            gc = s["glasses"]
            for sx_ in (-1, 1):
                head.append(box(0.004, 0.006, 0.120, gc,
                                center=(sx_ * (0.1005 * hw), 0.158, 0.060)))
        if s.get("goggle_lenses"):
            gf, gs, gl, gg = s["goggle_lenses"]
            head += [
                box(0.260, 0.032, 0.278, gs, center=(0, 0.226, -0.002)),
                box(0.188 * hw, 0.058, 0.022, gf, center=(0, 0.150, 0.128)),
                box(0.024, 0.026, 0.026, mix(gf, (0, 0, 0), .35), center=(0, 0.134, 0.132)),
            ]
            for sx_ in (-1, 1):
                head += [
                    box(0.020, 0.080, 0.044, gs, center=(sx_ * 0.114 * hw, 0.188, 0.095)),
                    box(0.068 * hw, 0.040, 0.010, gl, center=(sx_ * 0.048 * hw, 0.150, 0.138)),
                    box(0.022 * hw, 0.022, 0.006, gg,
                        center=(sx_ * 0.048 * hw - 0.016 * hw, 0.156, 0.142)),
                ]
        P["head"] = head
        short = s.get("sleeves") == "short"
        if short:
            P["uarm"] = [box(0.128, 0.16, 0.138, jac, center=(0, -0.075, 0)),
                         box(0.086, 0.17, 0.090, skin, center=(0, -0.22, 0))]
        else:
            P["uarm"] = [lb(0.115, 0.31, 0.125, jac, center=(0, -0.15, 0), bv=0.03)]
            if s.get("camo"):
                P["uarm"].append(box(0.119, 0.085, 0.129, s["camo"][0], center=(0, -0.17, 0)))
        if s.get("armband"):
            # cloth band hugging the sleeve (3 mm proud). The old 1.12x box stood
            # ~1 cm off every side and read as a floating red brick (M5 N10).
            ac = s["armband"]
            P["uarm_acc"] = [box(0.121, 0.07, 0.131, ac, center=(0, -0.08, 0),
                                 cols={"top": mix(ac, jac, .5), "bottom": mix(ac, (0, 0, 0), .45)})]
        else:
            P["uarm_acc"] = [box(0.12, 0.06, 0.13, acc or jac, center=(0, -0.08, 0))]
        cuff = s.get("cuff")
        if short:
            P["farm"] = [lb(0.080, 0.27, 0.084, skin, center=(0, -0.135, 0), bv=0.02)]
        else:
            P["farm"] = [lb(0.1, 0.27, 0.105, jac, center=(0, -0.135, 0), bv=0.025)]
        if s.get("bracelets"):
            # Stacked rock bracelets on the forearm: two dark bands with a
            # row of bright studs. Sized proud of the arm so the stack still
            # reads at line-up distance.
            band, stud = s["bracelets"]
            bw_f = 0.090 if short else 0.110
            bd_f = 0.094 if short else 0.115
            for by in (-0.205, -0.242):
                P["farm"].append(box(bw_f, 0.022, bd_f, band, center=(0, by, 0)))
            for sx_ in (-0.022, 0.0, 0.022):
                P["farm"].append(box(0.015, 0.015, 0.008, stud, center=(sx_, -0.205, bd_f / 2)))
                P["farm"].append(box(0.015, 0.015, 0.008, stud, center=(sx_, -0.205, -bd_f / 2)))
            for sx_ in (-bw_f / 2, bw_f / 2):
                for sz_ in (-0.018, 0.018):
                    P["farm"].append(box(0.008, 0.015, 0.015, stud, center=(sx_, -0.205, sz_)))
        if s.get("blood_hands"):
            glove = mix(glove, (96, 12, 14), .8)
        # M5 draws optional articulated palms at the wrist; legacy rigs and
        # GPU slots remain unchanged. Never draw two overlapping fists.
        if not s.get("articulated_hands"):
            if hd:
                # palm, curled fingers and a thumb; the fingers end where the
                # old fist did, so a hand resting on the ground sits the same.
                hw_f = 0.072 if short else 0.082
                hd_f = 0.084 if short else 0.095
                P["farm"] += [lb(hw_f, 0.06, hd_f, glove, center=(0, -0.305, 0.0), bv=0.02),
                              box(hw_f + 0.002, 0.036, 0.034, mix(glove, (255, 255, 255), .07),
                                  center=(0, -0.337, 0.042)),
                              box(0.024, 0.045, 0.038, glove, center=(0, -0.30, 0.05))]
            else:
                P["farm"].append(box(0.074 if short else 0.085, 0.09,
                                     0.082 if short else 0.095, glove, center=(0, -0.31, 0.0)))
        if cuff:
            P["farm"].append(box(0.09, 0.02, 0.1, cuff, center=(0, -0.262, 0.0)))
        if s.get("blood_hands"):      # blood up the wrist
            P["farm"].append(box(0.108, 0.05, 0.113, (88, 11, 14), center=(0, -0.245, 0.0)))
        if s.get("shorts"):
            P["thigh"] = [lb(0.166, 0.26, 0.176, pants, center=(0, -0.13, 0), bv=0.03),
                          lb(0.132, 0.19, 0.140, skin, center=(0, -0.355, 0), bv=0.025)]
        else:
            P["thigh"] = [lb(0.16, 0.45, 0.17, pants, center=(0, -0.225, 0), bv=0.035)]
            if s.get("camo"):
                P["thigh"].append(box(0.164, 0.11, 0.174, s["camo"][0], center=(0, -0.14, 0)))
                P["thigh"].append(box(0.164, 0.09, 0.174, s["camo"][1], center=(0, -0.32, 0)))
        if s.get("groin_wound"):
            P["thigh"].append(box(0.11, 0.18, 0.010, (76, 8, 12), center=(0.0, -0.10, 0.088)))
        if coat:
            ln = float(s.get("coat_len", 0.42))
            if hd:
                # front and back panels (the back flares past the hem) and a
                # darker hem band: the skirt moves as two cloths, not one tube
                hem = mix(coat, (0, 0, 0), .30)
                P["thigh"] += [
                    lb(0.19, ln, 0.11, coat, center=(0, -ln / 2 + 0.02, 0.045), bv=0.02),
                    lb(0.2, ln + 0.026, 0.11, mix(coat, (0, 0, 0), .10),
                       center=(0, (0.006 - ln) / 2, -0.045), bv=0.02),
                    box(0.198, 0.022, 0.116, hem, center=(0, -ln + 0.031, 0.045)),
                    box(0.208, 0.022, 0.116, hem, center=(0, -ln + 0.001, -0.045))]
            else:
                P["thigh"].append(box(0.19, ln, 0.2, coat, center=(0, -ln / 2 + 0.02, 0)))
        if s.get("shorts"):
            sock_col = s.get("socks") or skin
            P["shin"] = [lb(0.128, 0.16, 0.138, skin, center=(0, -0.08, 0), bv=0.025),
                         lb(0.136, 0.29, 0.146, sock_col, center=(0, -0.305, 0), bv=0.025)]
            if s.get("sock_trim") and s.get("socks"):
                P["shin"].append(box(0.144, 0.036, 0.154, s["sock_trim"],
                                     center=(0, -0.172, 0)))
        else:
            P["shin"] = [lb(0.135, 0.45, 0.145, pants, center=(0, -0.225, 0), bv=0.03)]
            if s.get("kneepads"):
                kp_c = s["kneepads"]
                P["shin"].append(box(0.116, 0.115, 0.026, kp_c, center=(0, -0.04, 0.072)))
                P["shin"].append(box(0.142, 0.028, 0.150, mix(kp_c, (0, 0, 0), .35),
                                     center=(0, -0.04, 0.0)))
        if s.get("boots_h"):          # rubber boots: shaft up the shin
            bh = 0.45 * float(s["boots_h"])
            P["shin"] += [box(0.15, bh, 0.16, boots, center=(0, -0.45 + bh / 2, 0)),
                          box(0.156, 0.02, 0.166, mix(boots, (255, 255, 255), .2), center=(0, -0.45 + bh, 0))]
        elif hd:
            # trouser break: the cuff falls over the top of the boot
            P["shin"].append(box(0.148, 0.05, 0.158, mix(pants, (110, 120, 140), .07),
                                 center=(0, -0.425, 0)))
        if s.get("rips"):             # worn-through knees
            P["shin"] += [box(0.07, 0.012, 0.004, s["rips"], center=(0, y_, 0.0745), skip=flat)
                          for y_ in (-0.03, -0.06, -0.15)]
        if hd:
            # boot body (top flush with the old foot, bottom 1 cm up), a
            # separate sole that owns the old lowest vertex, toe cap and heel
            P["foot"] = [lb(0.125, 0.09, 0.26, boots, center=(0, -0.045, 0.05), bv=0.03),
                         box(0.13, 0.022, 0.268, s.get("sole") or mix(boots, (0, 0, 0), .55),
                             center=(0, -0.089, 0.05)),
                         box(0.118, 0.05, 0.075, mix(boots, (95, 100, 112), .14),
                             center=(0, -0.062, 0.155)),
                         box(0.12, 0.05, 0.05, mix(boots, (0, 0, 0), .30),
                             center=(0, -0.062, -0.07))]
        else:
            P["foot"] = [box(0.125, 0.10, 0.26, boots, center=(0, -0.05, 0.05))]
            if s.get("sole"):
                P["foot"].append(box(0.13, 0.025, 0.265, s["sole"], center=(0, -0.088, 0.05)))
        # flatten each part list into (verts, faces) templates
        self._parts = {k: self._flatten(meshes) for k, meshes in P.items()}

    # posing ----------------------------------------------------------------
    def placements(self, pose, rifle_on=True):
        """Pose the skeleton without touching vertices.

        -> (places, joints, rifle_m, lift)
        places: [(slot, part_key, M, origin, ground, fb)] in draw order, where
        slot is the stable index used by GPU skinning (see SLOTS). joints are
        body-local (before ground contact and world translation)."""
        p = dict(NEUTRAL)
        p.update(pose)
        B = m_mul(rot_y(0.0), m_mul(rot_x(p["body_p"]), rot_z(p["body_r"])))
        return self._placements(p, B, rifle_on)

    def _placements(self, p, B, rifle_on):
        B0 = B
        sc = self._scale
        if sc != 1.0:
            B = tuple(x * sc for x in B)
        sin, cos, rad = math.sin, math.cos, math.pi / 180.0
        # Fast inline Euler matrices + products (avoid repeated rot_x/y/z + m_mul overhead)
        ry = p["twist"] * rad
        cy, sy = cos(ry), sin(ry)
        rx = p["spine"] * rad
        cx, sx_ = cos(rx), sin(rx)
        rz = p["spine_r"] * rad
        cz, sz = cos(rz), sin(rz)
        sxx, sxy, sxz = cx, sx_ * sz, sx_ * cz
        S = m_mul(B, (
            cy * cz + sy * sx_ * sz, -cy * sz + sy * sx_ * cz, sy * cx,
            cx * sz, cx * cz, -sx_,
            -sy * cz + cy * sx_ * sz, sy * sz + cy * sx_ * cz, cy * cx,
        ))
        hy = p["head_y"] * rad
        chy, shy = cos(hy), sin(hy)
        hp = p["head_p"] * rad
        chp, shp = cos(hp), sin(hp)
        H = m_mul(S, (
            chy, shy * shp, shy * chp,
            0.0, chp, -shp,
            -shy, chy * shp, chy * chp,
        ))
        hx = p["head_x"]
        neck = (S[0] * hx + S[1] * 0.62, S[3] * hx + S[4] * 0.62, S[6] * hx + S[7] * 0.62)
        places = []
        joints = {}
        o = (0.0, 0.0, 0.0)
        places.append((0, "pelvis", B, o, True, 0.0))
        places.append((1, "torso", S, o, True, 0.0))
        places.append((2, "head", H, neck, True, 0.0))
        parts = self._parts
        if not self.spec.get("hood"):
            places.append((3, "face", H, neck, False, PART_FB["face"]))
            if parts["face2"][1]:
                places.append((18, "face2", H, neck, False, PART_FB["face2"]))
        for slot, key in ((17, "chest"), (19, "chest2"), (20, "chest3")):
            if parts[key][1]:
                places.append((slot, key, S, o, False, PART_FB[key]))
        joints["head"] = (
            neck[0] + H[1] * 0.14 + H[2] * 0.02,
            neck[1] + H[4] * 0.14 + H[5] * 0.02,
            neck[2] + H[7] * 0.14 + H[8] * 0.02,
        )
        joints["chest"] = (S[1] * 0.36 + S[2] * 0.08, S[4] * 0.36 + S[5] * 0.08, S[7] * 0.36 + S[8] * 0.08)
        joints["pelvis"] = o
        sh_w = self._sh
        for side, sx, base in (("l", -1, 4), ("r", 1, 10)):
            sxw = sh_w * sx
            sh = (S[0] * sxw + S[1] * 0.5, S[3] * sxw + S[4] * 0.5, S[6] * sxw + S[7] * 0.5)
            ar = (p[side + "sh_r"] * sx) * rad
            ap = (-p[side + "sh_p"]) * rad
            ay = p.get(side + "sh_y", 0.0) * rad
            car, sar = cos(ar), sin(ar)
            cap, sap = cos(ap), sin(ap)
            cay, say = cos(ay), sin(ay)
            # rot_z(ar) * (rot_x(ap) * rot_y(ay))
            m00 = car * cay - sar * sap * say
            m01 = -sar * cap
            m02 = car * say + sar * sap * cay
            m10 = sar * cay + car * sap * say
            m11 = car * cap
            m12 = sar * say - car * sap * cay
            m20 = -cap * say
            m21 = sap
            m22 = cap * cay
            U = m_mul(S, (m00, m01, m02, m10, m11, m12, m20, m21, m22))
            places.append((base, "uarm", U, sh, True, 0.0))
            if side == "l":
                places.append((base + 1, "uarm_acc", U, sh, True, PART_FB["uarm_acc"]))
            el = (sh[0] - U[1] * 0.30, sh[1] - U[4] * 0.30, sh[2] - U[7] * 0.30)
            er = -p[side + "el"] * rad
            ce, se = cos(er), sin(er)
            F = (
                U[0], U[1] * ce + U[2] * se, -U[1] * se + U[2] * ce,
                U[3], U[4] * ce + U[5] * se, -U[4] * se + U[5] * ce,
                U[6], U[7] * ce + U[8] * se, -U[7] * se + U[8] * ce,
            )
            places.append((base + 2, "farm", F, el, True, 0.0))
            joints[side + "hand"] = (el[0] - F[1] * 0.31, el[1] - F[4] * 0.31, el[2] - F[7] * 0.31)
            hx_ = 0.1 * sx
            hip = (B[0] * hx_ - B[1] * 0.04, B[3] * hx_ - B[4] * 0.04, B[6] * hx_ - B[7] * 0.04)
            hr = (p[side + "hip_r"] * sx) * rad
            hp_ = (-p[side + "hip_p"]) * rad
            chr_, shr = cos(hr), sin(hr)
            chp_, shp_ = cos(hp_), sin(hp_)
            T = m_mul(B, (
                chr_, -shr * chp_, shr * shp_,
                shr, chr_ * chp_, -chr_ * shp_,
                0.0, shp_, chp_,
            ))
            places.append((base + 3, "thigh", T, hip, True, 0.0))
            kn = (hip[0] - T[1] * 0.45, hip[1] - T[4] * 0.45, hip[2] - T[7] * 0.45)
            kr = p[side + "kn"] * rad
            ck, sk = cos(kr), sin(kr)
            K = (
                T[0], T[1] * ck + T[2] * sk, -T[1] * sk + T[2] * ck,
                T[3], T[4] * ck + T[5] * sk, -T[4] * sk + T[5] * ck,
                T[6], T[7] * ck + T[8] * sk, -T[7] * sk + T[8] * ck,
            )
            places.append((base + 4, "shin", K, kn, True, 0.0))
            an = (kn[0] - K[1] * 0.45, kn[1] - K[4] * 0.45, kn[2] - K[7] * 0.45)
            ar_ = (p[side + "hip_p"] - p[side + "kn"] + p[side + "ank"]) * rad
            ca, sa = cos(ar_), sin(ar_)
            Fo = (
                K[0], K[1] * ca + K[2] * sa, -K[1] * sa + K[2] * ca,
                K[3], K[4] * ca + K[5] * sa, -K[4] * sa + K[5] * ca,
                K[6], K[7] * ca + K[8] * sa, -K[7] * sa + K[8] * ca,
            )
            places.append((base + 5, "foot", Fo, an, True, 0.0))
        rifle_m = None
        if self._rifle is not None and rifle_on:
            ry_ = p["rifle_y"] * rad
            rp_ = p["rifle_p"] * rad
            cry, sry = cos(ry_), sin(ry_)
            crp, srp = cos(rp_), sin(rp_)
            R = m_mul(B0, (
                cry, sry * srp, sry * crp,
                0.0, crp, -srp,
                -sry, cry * srp, cry * crp,
            ))
            hand = joints["rhand"]
            places.append((16, "rifle", R, hand, False, 0.0))
            muzzle = getattr(self, "_muzzle", None)
            if muzzle is not None:
                mx, my, mz = muzzle
                joints["muzzle"] = (
                    hand[0] + R[0] * mx + R[1] * my + R[2] * mz,
                    hand[1] + R[3] * mx + R[4] * my + R[5] * mz,
                    hand[2] + R[6] * mx + R[7] * my + R[8] * mz,
                )
            else:
                mz = self._muzzle_z
                joints["muzzle"] = (
                    hand[0] + R[1] * 0.015 + R[2] * mz,
                    hand[1] + R[4] * 0.015 + R[5] * mz,
                    hand[2] + R[7] * 0.015 + R[8] * mz,
                )
            rifle_m = R
        return places, joints, rifle_m, p["lift"]

    def ragdoll_nodes(self, pose, pos, yaw):
        """Extract 15 world-space ragdoll nodes from a posed rig."""
        p = dict(NEUTRAL)
        p.update(pose)
        B = m_mul(rot_y(yaw), m_mul(rot_x(p["body_p"]), rot_z(p["body_r"])))
        places, _joints, _rifle_m, lift = self._placements(p, B, rifle_on=False)
        uniq = self._unique_verts()
        part_r = self._part_r
        miny = 1e9
        for _slot, key, M, org, ground, _fb in reversed(places):
            if not ground:
                continue
            m3, m4, m5 = M[3], M[4], M[5]
            oy = org[1]
            rb = part_r[key]
            if rb > 0.0:
                rs = math.sqrt(m3 * m3 + m4 * m4 + m5 * m5)
                if oy - rs * rb >= miny:
                    continue
            for (x, y, z) in uniq[key]:
                q = m3 * x + m4 * y + m5 * z + oy
                if q < miny:
                    miny = q
        px, py, pz = pos[0], pos[1] - miny + lift, pos[2]
        by_slot = {slot: (M, (org[0] + px, org[1] + py, org[2] + pz))
                   for slot, _key, M, org, _g, _fb in places}
        S, pel = by_slot[1]
        H, neck = by_slot[2]
        F_l, lel = by_slot[6]
        F_r, rel = by_slot[12]
        return {
            "pelvis": pel,
            "chest": v_add(pel, m_apply(S, (0.0, 0.425, 0.0))),
            "head": v_add(neck, m_apply(H, (0.0, 0.18, 0.0))),
            "lsh": by_slot[4][1],
            "rsh": by_slot[10][1],
            "lel": lel,
            "rel": rel,
            "lhand": v_add(lel, m_apply(F_l, (0.0, -0.31, 0.0))),
            "rhand": v_add(rel, m_apply(F_r, (0.0, -0.31, 0.0))),
            "lhip": by_slot[7][1],
            "rhip": by_slot[13][1],
            "lkn": by_slot[8][1],
            "rkn": by_slot[14][1],
            "lfoot": by_slot[9][1],
            "rfoot": by_slot[15][1],
        }

    def places_from_nodes(self, nodes, floor_y=None, head_yaw=0.0, rifle_m=None):
        """Build world-space ``(places, joints)`` directly from 15 ragdoll nodes."""
        sc = self._scale
        scale_m = (lambda M: tuple(x * sc for x in M)) if sc != 1.0 else (lambda M: M)
        pel = tuple(nodes["pelvis"])
        lsh, rsh = nodes["lsh"], nodes["rsh"]
        sh_mid = ((lsh[0] + rsh[0]) * 0.5, (lsh[1] + rsh[1]) * 0.5, (lsh[2] + rsh[2]) * 0.5)
        torso_y = v_sub(sh_mid, pel)
        S0 = _basis_xy(v_sub(rsh, lsh), torso_y)
        B0 = _basis_xy(v_sub(nodes["rhip"], nodes["lhip"]), torso_y)
        S = scale_m(S0)
        B = scale_m(B0)
        Sx = _col_x(S0)
        Bx = _col_x(B0)
        neck = v_add(pel, m_apply(S, (0.0, 0.62, 0.0)))
        H0 = _basis_xy(Sx, v_sub(nodes["head"], neck))
        if head_yaw:
            H0 = m_mul(H0, rot_y(head_yaw))
        H = scale_m(H0)
        places = [
            (0, "pelvis", B, pel, True, 0.0),
            (1, "torso", S, pel, True, 0.0),
            (2, "head", H, neck, True, 0.0),
        ]
        if not self.spec.get("hood"):
            places.append((3, "face", H, neck, False, PART_FB["face"]))
            if self._parts["face2"][1]:
                places.append((18, "face2", H, neck, False, PART_FB["face2"]))
        for slot, key in ((17, "chest"), (19, "chest2"), (20, "chest3")):
            if self._parts[key][1]:
                places.append((slot, key, S, pel, False, PART_FB[key]))
        joints = {
            "pelvis": pel,
            "chest": v_add(pel, m_apply(S, (0.0, 0.36, 0.08))),
            "head": v_add(neck, m_apply(H, (0.0, 0.14, 0.02))),
            "rifle_m": None,
        }
        for side, sx, base in (("l", -1, 4), ("r", 1, 10)):
            sh_w = v_add(pel, m_apply(S, (self._sh * sx, 0.5, 0.0)))
            el_n, hd_n = nodes[side + "el"], nodes[side + "hand"]
            u_dir = v_sub(el_n, sh_w)
            f_dir = v_sub(hd_n, el_n)
            bend = v_cross(f_dir, u_dir)
            if v_dot(bend, Sx) < 0.0:
                bend = (-bend[0], -bend[1], -bend[2])
            w_b = min(1.5, v_len(bend) * 4.0)
            U0 = _basis_xy((Sx[0] * 0.4 + bend[0] * w_b, Sx[1] * 0.4 + bend[1] * w_b, Sx[2] * 0.4 + bend[2] * w_b),
                           (-u_dir[0], -u_dir[1], -u_dir[2]))
            U = scale_m(U0)
            places.append((base, "uarm", U, sh_w, True, 0.0))
            if side == "l":
                places.append((base + 1, "uarm_acc", U, sh_w, True, PART_FB["uarm_acc"]))
            el_w = v_add(sh_w, m_apply(U, (0.0, -0.30, 0.0)))
            f_seg = v_sub(hd_n, el_w)
            F0 = _basis_xy(_col_x(U0), (-f_seg[0], -f_seg[1], -f_seg[2]))
            F = scale_m(F0)
            places.append((base + 2, "farm", F, el_w, True, 0.0))
            joints[side + "hand"] = v_add(el_w, m_apply(F, (0.0, -0.31, 0.0)))

            hip_w = v_add(pel, m_apply(B, (0.1 * sx, -0.04, 0.0)))
            kn_n, ft_n = nodes[side + "kn"], nodes[side + "foot"]
            t_dir = v_sub(kn_n, hip_w)
            s_dir = v_sub(ft_n, kn_n)
            kbend = v_cross(t_dir, s_dir)
            if v_dot(kbend, Bx) < 0.0:
                kbend = (-kbend[0], -kbend[1], -kbend[2])
            kw = min(1.5, v_len(kbend) * 4.0)
            T0 = _basis_xy((Bx[0] * 0.4 + kbend[0] * kw, Bx[1] * 0.4 + kbend[1] * kw, Bx[2] * 0.4 + kbend[2] * kw),
                           (-t_dir[0], -t_dir[1], -t_dir[2]))
            T = scale_m(T0)
            places.append((base + 3, "thigh", T, hip_w, True, 0.0))
            kn_w = v_add(hip_w, m_apply(T, (0.0, -0.45, 0.0)))
            s_seg = v_sub(ft_n, kn_w)
            K0 = _basis_xy(_col_x(T0), (-s_seg[0], -s_seg[1], -s_seg[2]))
            K = scale_m(K0)
            places.append((base + 4, "shin", K, kn_w, True, 0.0))
            an_w = v_add(kn_w, m_apply(K, (0.0, -0.45, 0.0)))
            Fo0 = m_mul(K0, rot_x(26.0))
            if floor_y is not None:
                fy_lim = float(floor_y) - 0.005
                toe_y = an_w[1] + m_apply(Fo0, (0.0, -0.095 * sc, 0.175 * sc))[1]
                heel_y = an_w[1] + m_apply(Fo0, (0.0, -0.095 * sc, -0.075 * sc))[1]
                toe_dip = fy_lim - toe_y
                heel_dip = fy_lim - heel_y
                if toe_dip > heel_dip and toe_dip > 0.0:
                    fix = min(55.0, math.degrees(math.asin(min(1.0, toe_dip / max(0.08, 0.175 * sc)))))
                    Fo0 = m_mul(K0, rot_x(26.0 - fix))
                elif heel_dip > 0.0:
                    fix = min(55.0, math.degrees(math.asin(min(1.0, heel_dip / max(0.05, 0.095 * sc)))))
                    Fo0 = m_mul(K0, rot_x(26.0 + fix))
            places.append((base + 5, "foot", scale_m(Fo0), an_w, True, 0.0))
        if rifle_m is not None and self._rifle is not None:
            places.append((16, "rifle", rifle_m, joints["rhand"], False, 0.0))
            joints["rifle_m"] = rifle_m
        return places, joints

    def pose_world(self, pose, pos, yaw, rifle_on=True):
        """Skeleton-only posing for GPU skinning (engine3d.gl).

        -> (places, joints) with joints in world space exactly as build()
        returns them. Ground contact uses each part's unique vertices, so the
        result matches build() without transforming the whole mesh."""
        if "_places" in pose:
            joints = dict(pose.get("_joints") or {})
            joints.setdefault("rifle_m", None)
            places = pose["_places"]
            if not rifle_on:
                places = [pl for pl in places if pl[1] != "rifle"]
            return places, joints, (0.0, 0.0, 0.0)
        p = dict(NEUTRAL)
        p.update(pose)
        B = m_mul(rot_y(yaw), m_mul(rot_x(p["body_p"]), rot_z(p["body_r"])))
        places, joints, rifle_m, lift = self._placements(p, B, rifle_on)
        uniq = self._unique_verts()
        part_r = self._part_r
        miny = 1e9
        for _slot, key, M, org, ground, _fb in reversed(places):
            if not ground:
                continue
            m3, m4, m5 = M[3], M[4], M[5]
            oy = org[1]
            rb = part_r[key]
            if rb > 0.0:
                rs = math.sqrt(m3 * m3 + m4 * m4 + m5 * m5)
                if oy - rs * rb >= miny:
                    continue
            for (x, y, z) in uniq[key]:
                q = m3 * x + m4 * y + m5 * z + oy
                if q < miny:
                    miny = q
        dy = -miny + lift
        px, py, pz = pos
        py += dy
        for k, v in list(joints.items()):
            joints[k] = (v[0] + px, v[1] + py, v[2] + pz)
        joints["rifle_m"] = rifle_m
        return places, joints, (px, py, pz)

    def _unique_verts(self):
        u = getattr(self, "_uniq", None)
        if u is None:
            u = {k: list(dict.fromkeys(v)) for k, (v, _f) in self._parts.items()}
            self._part_r = {k: max((math.sqrt(x * x + y * y + z * z) for x, y, z in pts), default=0.0)
                            for k, pts in u.items()}
            self._uniq = u
        return u

    def build(self, pose, pos, yaw, rifle_on=True, extra=None):
        """-> (world_verts, faces, joints) faces ready for Renderer.add_dynamic.
        joints: dict of world positions (head, rhand, lhand, pelvis, chest, muzzle)."""
        if "_places" in pose:
            joints = dict(pose.get("_joints") or {})
            out_v, out_f = [], []
            for _slot, key, M, origin, _ground, fb in pose["_places"]:
                if key == "rifle":
                    if not rifle_on or self._rifle is None:
                        continue
                    base = len(out_v)
                    for v in self._rifle.verts:
                        q = m_apply(M, v)
                        out_v.append((q[0] + origin[0], q[1] + origin[1], q[2] + origin[2]))
                    for idx, col, layer, ds, em in self._rifle.faces:
                        out_f.append((tuple(i + base for i in idx), col, layer, ds, None, em))
                    continue
                verts, faces = self._parts[key]
                base = len(out_v)
                for v in verts:
                    q = m_apply(M, v)
                    out_v.append((q[0] + origin[0], q[1] + origin[1], q[2] + origin[2]))
                for idx, col, layer, ds, em in faces:
                    out_f.append((tuple(i + base for i in idx), col, layer, ds, None, em, fb))
            joints.setdefault("rifle_m", None)
            return out_v, out_f, joints
        p = dict(NEUTRAL)
        p.update(pose)
        B = m_mul(rot_y(yaw), m_mul(rot_x(p["body_p"]), rot_z(p["body_r"])))
        places, joints, rifle_m, lift = self._placements(p, B, rifle_on)
        out_v, out_f = [], []
        ground_v = []
        for _slot, key, M, origin, ground, fb in places:
            if key == "rifle":
                base = len(out_v)
                for v in self._rifle.verts:
                    q = m_apply(M, v)
                    out_v.append((q[0] + origin[0], q[1] + origin[1], q[2] + origin[2]))
                for idx, col, layer, ds, em in self._rifle.faces:
                    out_f.append((tuple(i + base for i in idx), col, layer, ds, None, em))
                continue
            verts, faces = self._parts[key]
            base = len(out_v)
            for v in verts:
                q = m_apply(M, v)
                out_v.append((q[0] + origin[0], q[1] + origin[1], q[2] + origin[2]))
            if ground:
                ground_v.append((base, len(out_v)))
            for idx, col, layer, ds, em in faces:
                out_f.append((tuple(i + base for i in idx), col, layer, ds, None, em, fb))
        # ground contact: lowest body vertex sits on y = 0, plus lift
        miny = min(out_v[i][1] for a, b in ground_v for i in range(a, b))
        dy = -miny + lift
        px, py, pz = pos
        py += dy
        out_v = [(x + px, y + py, z + pz) for x, y, z in out_v]
        for k, v in list(joints.items()):
            joints[k] = (v[0] + px, v[1] + py, v[2] + pz)
        joints["rifle_m"] = rifle_m
        return out_v, out_f, joints


# GPU skinning slot table: slot -> part key (see Humanoid._placements).
SLOTS = ("pelvis", "torso", "head", "face",
         "uarm", "uarm_acc", "farm", "thigh", "shin", "foot",
         "uarm", None, "farm", "thigh", "shin", "foot",
         "rifle", "chest", "face2", "chest2", "chest3")
# depth bias (metres) for decal parts; both backends read this
PART_FB = {"face": 0.09, "face2": 0.1, "chest": 0.05, "chest2": 0.06, "chest3": 0.07,
           "uarm_acc": 0.015}


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
