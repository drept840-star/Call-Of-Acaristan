"""surfaces.py - floor-material resolver for material-matched footsteps.

Resolves the exact surface material under the player across every playable
mission and 3D scene:
  - 2D / 2.5D missions (M1-M6, WALK, ARENA): explicit zone rects -> live map
    tile character -> mission/stage default.
  - 3D scenes: dedicated world-coordinate resolvers for M6 yard3d, M7 farmyard
    and night raid3d, M8 Revenge trap3d (Route 12 + catwalk), and M8 Duty
    mansion3d (grounds, marble hall, carpet runner, hardwood rooms, terrace).

Dependency-free at import time (no pygame, no game imports) so core, entities,
and missions can import it without cycles.
"""
import math
import sys

TILE = 64


def _r(c0, r0, c1, r1):
    return (c0 * TILE, r0 * TILE, c1 * TILE, r1 * TILE)


# (rect, material). First match wins; specific zone overrides win over map tiles.
MATERIAL_ZONES = {
    "MISSION1": [
        (_r(14, 23, 18, 26), "wet"),       # puddle by the bay gate
        (_r(12, 20, 20, 26), "metal"),     # warehouse bay / steel plates
        (_r(2, 4, 12, 12), "debris"),      # yard rubble
        (_r(2, 19, 11, 26), "wood"),       # wooden crate/staging aisle
    ],
    "MISSION2": [
        (_r(20, 16, 30, 24), "metal"),     # tanker pad / truck deck
        (_r(30, 8, 40, 16), "debris"),     # garden rubble
        (_r(10, 20, 14, 24), "water"),     # flooded ditch
    ],
    "MISSION3": [
        (_r(16, 30, 20, 34), "wet"),       # shower row
        (_r(20, 20, 32, 28), "grate"),     # service corridors
        (_r(36, 32, 46, 42), "metal"),     # comms server room
    ],
    "MISSION4": [
        (_r(16, 12, 26, 20), "tile"),      # broadcast station interior
    ],
    "MISSION5": [
        (_r(20, 1, 28, 7), "carpet"),      # Vasile's office rug (STAGE_HQ)
    ],
    "WALK": [
        (_r(36, 1, 45, 11), "wood"),       # harbor dock / pier planking
        (_r(19, 7, 30, 11), "debris"),     # warehouse approach rubble
        (_r(10, 8, 17, 11), "wet"),        # damp alley between containers
    ],
}

DEFAULT_MATERIAL = "concrete"

# Material -> (sound_prefix, variant_count)
_FOOT_PREFIX = {
    "concrete": ("footstep", 3),
    "asphalt": ("footstep", 3),
    "metal": ("footstep_metal", 3),
    "grate": ("footstep_grate", 3),
    "wood": ("footstep_wood", 3),
    "dirt": ("footstep_dirt", 3),
    "grass": ("footstep_grass", 3),
    "gravel": ("footstep_gravel", 3),
    "debris": ("footstep_debris", 3),
    "snow": ("footstep_snow", 3),
    "wet": ("footstep_wet", 3),
    "water": ("footstep_water", 3),
    "mud": ("footstep_mud", 3),
    "tile": ("footstep_tile", 3),
    "carpet": ("footstep_carpet", 3),
    "hay": ("footstep_hay", 3),
}

# All canonical materials supported by the footstep bank.
MATERIALS = tuple(_FOOT_PREFIX.keys())


_MISSION_GRID_ATTR = {
    "MISSION1": ("missions.m1.map", "mission1_map", None),
    "MISSION2": ("missions.m2.world", "MISSION2_MAP", None),
    "MISSION3": ("missions.m3.maps", "MISSION3_MAP", "mission3_stage"),
    "MISSION4": ("missions.m4.maps", "MISSION4_MAP", "mission4_stage"),
    "MISSION5": ("missions.m5.maps", "MISSION5_MAP", "m5_stage"),
    "MISSION6": ("missions.m6.maps", "MISSION6_MAP", "m6_stage"),
    "WALK": ("missions.walking_sim", "walk_map", None),
}


def _active_grid_and_stage(mission):
    """Look up the already-loaded mission's active tile grid and stage id.

    Reads ``sys.modules`` instead of importing mission packages so ``core``
    stays free of ``shared -> mission`` import edges.
    """
    spec = _MISSION_GRID_ATTR.get(mission)
    if spec is None:
        return None, None
    mod_name, attr, stage_attr = spec
    mod = sys.modules.get(mod_name)
    grid = getattr(mod, attr, None) if mod is not None else None
    stage = None
    if stage_attr:
        state_mod = sys.modules.get("core.state")
        st = getattr(state_mod, "STATE", None) if state_mod is not None else None
        stage = getattr(st, stage_attr, None) if st is not None else None
    return grid, stage


def _tile_char_at(grid, x, y):
    if not grid:
        return None
    col = int(x // TILE)
    row = int(y // TILE)
    if 0 <= row < len(grid) and 0 <= col < len(grid[row]):
        return grid[row][col]
    return None


def _material_from_tile(mission, ch, stage=None):
    """Map a mission tile character (+ optional stage) to a surface material."""
    if not ch:
        return None

    if mission == "MISSION1":
        return {"d": "debris", "r": "wet", "f": "tile"}.get(ch)

    if mission == "MISSION2":
        return {"g": "grass", "d": "dirt", "s": "gravel", "O": "tile"}.get(ch)

    if mission == "MISSION3":
        if ch in ("O", "S"):
            return "tile"
        if ch == "L":
            return "grate"
        if ch == "M":
            return "metal"
        if ch == "g":
            return "grass"
        return "tile" if stage in ("cellblock", "archives", "broadcast") else "concrete"

    if mission == "MISSION4":
        if ch in ("F", "O"):
            return "tile"
        if ch == "w":
            return "water"
        if ch == "b":
            return "debris"
        if ch == "R":
            return "gravel"
        return "concrete"

    if mission == "MISSION5":
        if ch == "W":
            return "water"
        if ch == "S":
            return "metal"
        if stage == "hq":
            return "tile" if ch in ("O", "F", "L", ".") else "concrete"
        if stage == "quarter":
            return "wet" if ch == "." else ("concrete" if ch == "d" else "tile")
        if stage == "print":
            return "wood" if ch in ("O", "F", "L") else "concrete"
        if stage == "tunnel":
            return "grate" if ch == "L" else "wet"
        return "wet" if ch == "." else "concrete"

    if mission == "MISSION6":
        if ch == "Y":
            return "wood"
        if ch == "L":
            return "concrete"
        if ch == "g":
            return "snow"
        if ch == ".":
            if stage in ("rail", "boxcar", "train"):
                return "gravel"
            return "snow"
        return "snow"

    return None


def material_at(x, y, mission, tile_char=None, stage=None):
    """Return the floor material name at 2D/2.5D world coords ``(x, y)``."""
    # Check explicit mission-stage-scoped or general zone overrides first.
    if mission == "MISSION5":
        if stage is None:
            _g, stage = _active_grid_and_stage(mission)
        if stage == "hq":
            for rect, mat in MATERIAL_ZONES.get("MISSION5", ()):
                x0, y0, x1, y1 = rect
                if x0 <= x <= x1 and y0 <= y <= y1:
                    return mat
    else:
        for rect, mat in MATERIAL_ZONES.get(mission, ()):
            x0, y0, x1, y1 = rect
            if x0 <= x <= x1 and y0 <= y <= y1:
                return mat

    # Live tile lookup from the mission's active grid.
    if tile_char is None:
        grid, live_stage = _active_grid_and_stage(mission)
        if stage is None:
            stage = live_stage
        tile_char = _tile_char_at(grid, x, y)

    mat = _material_from_tile(mission, tile_char, stage=stage)
    if mat:
        return mat
    return DEFAULT_MATERIAL


def footstep_prefix(material, walk=False):
    """Return ``(sound_prefix, variant_count)`` for ``material``."""
    if walk and material in ("concrete", "asphalt"):
        return ("footstep_walk", 3)
    return _FOOT_PREFIX.get(material, _FOOT_PREFIX["concrete"])


# ── 3D scene & Arena material resolvers ─────────────────────────────────────

def m6_yard_material(x, y, z, signal_box=None):
    """Surface material for M6 3D rail yard fight (``yard3d.py``)."""
    if signal_box is not None:
        (sx, sz), (bw, bd) = signal_box[0], signal_box[1][:2]
        if abs(x - sx) <= bw * 0.5 and abs(z - sz) <= bd * 0.5:
            return "wood"
    else:
        t_mod = sys.modules.get("missions.m6.train3d")
        if t_mod is not None and hasattr(t_mod, "SIGNAL_BOX"):
            sx, sz = t_mod.SIGNAL_BOX
            bw, bd, _bh = t_mod.SIGNAL_BOX_SIZE
            if abs(x - sx) <= bw * 0.5 and abs(z - sz) <= bd * 0.5:
                return "wood"
    # Elevated station platform (concrete)
    if y >= 0.30 or z >= 4.2:
        return "concrete"
    # Freight siding & main railway ballast tracks (gravel)
    if (-8.2 <= z <= -4.4) or (0.8 <= z <= 4.2):
        return "gravel"
    # Open winter snow clearing
    return "snow"


def m7_farm_material(ground_kind):
    """Map M7 farmyard ``_ground_kind`` to a footstep material."""
    return {
        "grass": "grass",
        "dirt": "dirt",
        "pen": "mud",
        "track": "gravel",
        "hay": "hay",
    }.get(ground_kind, "dirt")


def m7_raid_material(x, z):
    """Surface material for M7 3D night raid (``raid3d.py``)."""
    # Well stone flagstones
    if math.hypot(x - 1.0, z - 4.0) <= 2.9:
        return "concrete"
    # Barn apron straw / hay
    if 6.0 <= x <= 19.5 and 4.5 <= z <= 8.5:
        return "hay"
    # Gravel farm entrance track
    if -3.6 <= x <= 3.6 and z <= -4.0:
        return "gravel"
    # House wooden porch strip
    if -16.8 <= x <= -7.2 and 5.2 <= z <= 7.2:
        return "wood"
    # Orchard & outer grass pastures
    if x >= 20.2 or z >= 13.5 or (z <= -16.2 and abs(x) > 3.6):
        return "grass"
    # Packed farmyard earth
    return "dirt"


def m8_trap_material(x, z, on_catwalk=False, tile_char=None, tanker_pos=None):
    """Surface material for M8 Revenge Route 12 trap (``trap3d.py``)."""
    if on_catwalk:
        return "grate"
    if tanker_pos is not None:
        tx, tz = tanker_pos
        if abs(x - tx) <= 5.0 and abs(z - tz) <= 3.0:
            return "metal"
    ch = tile_char
    if ch is None:
        s3 = sys.modules.get("missions.m8.revenge.set3d")
        m2w = sys.modules.get("missions.m2.world")
        if s3 is not None:
            tx, tz = s3.TANKER[0]
            if abs(x - tx) <= 5.0 and abs(z - tz) <= 3.0:
                return "metal"
            if m2w is not None and hasattr(m2w, "MISSION2_MAP"):
                grid = m2w.MISSION2_MAP
                col = int((x - s3.OX) / s3.TS)
                row = int((s3.OZ - z) / s3.TS)
                if 0 <= row < len(grid) and 0 <= col < len(grid[row]):
                    ch = grid[row][col]
    if ch == "g":
        return "grass"
    if ch == "d":
        return "dirt"
    if ch == "s":
        return "gravel"
    if ch == "O":
        return "tile"
    return "concrete"


def m8_mansion_material(x, y, z):
    """Surface material for M8 Duty estate assault (``mansion3d.py``)."""
    # First floor & elevated terraces/balconies (FF ~= 4.5)
    if y >= 3.2:
        if z >= 35.8 or z <= 0.1:
            return "tile"       # stone terrace & front balconies
        # Study & master bedroom carpets
        if (-3.5 <= x <= 3.5 and 29.0 <= z <= 35.0) or (4.5 <= x <= 11.5 and 30.0 <= z <= 35.0):
            return "carpet"
        return "wood"           # polished hardwood gallery & upper rooms
    # Grand staircase red carpet runner (between GF and FF)
    if y >= 0.75 and abs(x) <= 2.6 and 16.5 <= z <= 27.0:
        return "carpet"
    # Ground floor interior (GF ~= 0.5, x in -13..13, z in 0..36)
    if y >= 0.35 and abs(x) <= 13.2 and 0.0 <= z <= 36.2:
        if abs(x) <= 2.0 and 1.5 <= z <= 18.0:
            return "carpet"     # grand hall crimson runner
        if x >= 3.5 and z >= 25.0:
            return "wood"       # dining room parquet
        return "tile"           # cold marble grand hall & security room
    # Portico front steps & porch
    if abs(x) <= 4.0 and -4.3 <= z <= 0.1:
        return "tile"
    # Outdoor estate grounds: central gravel drive & forecourt vs grass lawns
    if abs(x) <= 4.5 or (abs(x) <= 14.5 and -18.5 <= z <= -4.0):
        return "gravel"
    return "grass"


def arena_material(map_name, x, y, map_rows=None):
    """Surface material for multiplayer arena maps."""
    name = (map_name or "yard").lower()
    col = int(x // TILE)
    row = int(y // TILE)
    if map_rows:
        ch = _tile_char_at(map_rows, x, y)
        if ch == "g":
            return "grass"
        if ch == "Y":
            return "wood"
    if name in ("yard", "border_rail") or "snow" in name or "rail" in name:
        if 16 <= col <= 23 and 7 <= row <= 14:
            return "wood"      # off-center Signal House floorboards
        if row in (3, 4, 18, 19):
            return "gravel"    # twin rail track ballast
        return "snow"
    if name in ("crossfire", "route12"):
        if (11 <= col <= 24 and 1 <= row <= 4) or (14 <= col <= 21 and 6 <= row <= 12):
            return "concrete"  # north guardhouse & toll island apron
        if 13 <= col <= 22 and 16 <= row <= 18:
            return "concrete"  # south culvert bunker
        if row >= 15:
            return "grass"     # south wooded roadside ditch
        if row <= 4:
            return "gravel"    # north customs gravel pull-off
        return "asphalt"
    if name in ("foundry", "printworks"):
        if 5 <= col <= 19 and 3 <= row <= 14:
            return "concrete"  # indoor NW Press Hall concrete floor
        if 24 <= col <= 31 and 17 <= row <= 21:
            return "wood"      # SE Dispatch Office floorboards
        return "wet"           # rain-slick East Avenue & SW alley courtyard
    if name in ("fallow", "fallow_yard"):
        if (3 <= col <= 13 and 3 <= row <= 10) or (20 <= col <= 31 and 14 <= row <= 21):
            return "wood"      # NW timber barn & SE farmhouse floorboards
        if ((col >= 21 and row <= 11) or (col <= 14 and row >= 15)
                or col <= 2 or col >= 32 or row <= 2 or row >= 23):
            return "grass"     # NE & SW pine orchards & outer pasture
        return "dirt"
    if name in ("marble", "marble_hall"):
        if 13 <= col <= 16 and 4 <= row <= 19:
            return "carpet"    # crimson central nave runner
        if 3 <= col <= 9 and 5 <= row <= 18:
            return "wood"      # West Presidential Study parquet
        return "tile"          # polished marble nave & East Security/Archives
    if name == "north_customs":
        if 7 <= col <= 17 and 8 <= row <= 16:
            return "concrete"  # Site A covered customs shed apron
        if 39 <= col <= 54 and 7 <= row <= 23:
            return "gravel"    # Site B rail siding track ballast
        if 26 <= col <= 29 and 14 <= row <= 19:
            return "wood"      # Mid checkpoint booth floor
        return "snow"
    if name == "press_house":
        if 3 <= col <= 17 and 7 <= row <= 21:
            return "concrete"  # Site A indoor Press Hall concrete floor
        if 19 <= col <= 36 and 6 <= row <= 30:
            return "carpet" if 27 <= col <= 28 else "tile"  # Mid Marble Atrium
        if col >= 38 and 6 <= row <= 30:
            return "wet"       # Site B rain-slicked Loading Yard
        return "asphalt"
    if "depot" in name or "warehouse" in name:
        return "metal" if (col + row) % 7 == 0 else "concrete"
    return "concrete"
