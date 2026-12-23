"""Handcrafted Acaristan multiplayer arena layouts and prop colliders.

Kept headless (only pygame.Rect for collision geometry) so ``missions.arena``
and automated tests run without a display.

Tile legend
-----------
  #  full wall (blocks movement and bullets)
  +  waist-high cover (blocks movement and low 3D bullets; shoot over)
  =  windowed embrasure wall (blocks movement + sill/lintel; shoot through)
  ^  overhead roof / canopy (walk and shoot freely underneath)
  .  open floor
  1-8 spawn points
  R  health medkit pickup
  B  armour plate pickup
  W  OS-12 assault-rifle pickup
  M  K-9 SMG pickup
  S  Fallow 12 shotgun pickup
"""

import pygame

from core.config import TILE_SIZE
from net import protocol as P
from missions.defusal_maps import (
    ARENA_NORTH_CUSTOMS,
    ARENA_PRESS_HOUSE,
    DEFUSAL_ARENAS,
    DEFUSAL_MAP_KEYS,
    DEFUSAL_MAP_PROPS,
    DEFUSAL_MAP_SUBTITLES,
    DEFUSAL_MAP_TITLES,
    DEFUSAL_MAX_PLAYERS,
)

# Direct-3D world metrics (shared with missions/arena.py and ui/arena_view3d.py)
K_3D = 1.6 / float(TILE_SIZE)
WALL_H_3D = 3.2
OUTER_WALL_H_3D = 4.6
COVER_H_3D = 0.95
WINDOW_SILL_H_3D = 1.05
WINDOW_HEAD_H_3D = 2.15
CANOPY_Y_3D = 3.12

SOLID_TILES = "#"
SPAWN_TILES = "12345678"
PASSABLE_TILES = "+"
WINDOW_TILES = "="
CANOPY_TILES = "^"

# ── Arena 1: "yard" -> BORDER RAIL (36x24 = 57.6 x 38.4 m, 8 players) ────
# Asymmetric M6 snowbound freight siding: staggered 4-tile boxcars on twin
# rail lines, off-center gabled Signal House, west fuel shelter, NE KRAP van
# customs yard, and SE army truck loading bay.
ARENA_YARD = [
    "####################################",
    "#1..#.....7..........#...........2.#",
    "#...#....+...........#..+..R.......#",
    "#..##....####..M.....####.....###..#",
    "#........####........####.......####",
    "#.........+......B........+........#",
    "#..R.....#...............#.........#",
    "####..+..#......##=..=##.#.........#",
    "#........#......#^^^^^^#.#....##...#",
    "#..#^^...+......=^^^^^^=......#....#",
    "#..#^^..........^..W...^..+...#S...#",
    "#5.#^S..........^......^......#....#",
    "#..#^^...+......=^^^^^^=..+...##...#",
    "#..#^^..........#^^^^^^#...........#",
    "#........#......##=..=##.#..+....6.#",
    "####.....#...............#.....#####",
    "#......+.+...............#.........#",
    "#...B..............+...............#",
    "#..#....####....####.....#.........#",
    "#..#....####.M..####.....#.........#",
    "#..#..........+..........#...R.....#",
    "#3.#..+..........8...#...#.....4...#",
    "#....................#.............#",
    "####################################",
]

# ── Arena 2: "crossfire" -> ROUTE 12 (36x20 = 57.6 x 32.0 m, 4 players) ──
# Elongated amber-dusk highway ambush: north border guardhouse & customs lot,
# two-lane asphalt highway under a cantilevered toll gantry with staggered
# convoy wrecks (IPA truck + sedan + KRAP van), and a south pine ditch + bunker.
ARENA_CROSSFIRE = [
    "####################################",
    "#1..#......#............#........2.#",
    "#...#..B...#^^^^^^M^^^^^#...R......#",
    "#..##......=^^^^^^^^^^^^=..........#",
    "#..........###=..==..=###......#####",
    "#......+..........+................#",
    "#.............###==###.............#",
    "#.............#^^^^^^#.....+.......#",
    "#...#......+..^^^^^^^^.............#",
    "#...#.........^^^W^^^^..........M..#",
    "#..S#.........^^^^^^^^.............#",
    "#...#.........#^^^^^^#.............#",
    "#.............###==###.....+.......#",
    "#......+...........................#",
    "#####..........+.............#.....#",
    "#.......R..............B.....#.....#",
    "#............##==..==##............#",
    "#3..#..+.....#...S....#......#...4.#",
    "#...#........#........#......#.....#",
    "####################################",
]

# ── Arena 3: "foundry" -> PRINT WORKS (34x26 = 54.4 x 41.6 m, 8 players) ─
# Asymmetric M5 Lower Quarter block: covered NW brick Press Hall housing twin
# rotary printing presses, wide rain-slick East Curfew Avenue with parked
# vehicles, SE Dispatch Office, and a wet SW loading-alley courtyard.
ARENA_FOUNDRY = [
    "##################################",
    "#1..#...........5..#...........2.#",
    "#...#....+.........#..+..........#",
    "#..####=..==..=#####........##...#",
    "#....#^^^^^^^^^^^^^#.........#...#",
    "#....#^^^+^^^^^+^^^=.R.......#...#",
    "#....=^^^^^^^^^^^^^=.........#####",
    "###..#^^^^^^^^^^^^^#..+..........#",
    "#..R.#^^^^^^W^^^^^^..+...........#",
    "#....#^^^^^^^^^^^^^..............#",
    "#7.#.#^^^+^^^^^+^^^#.............#",
    "#..#.#^S^^^^^^^^^^^=....+........#",
    "#..#.#^^^^^^^^^^^^^=.............#",
    "#....#^^^^^^^^^^^^^#.........#...#",
    "#....####==...==####..+......#..6#",
    "####....................##..###..#",
    "#......+.....+..........#........#",
    "#..B............+.......=..^^^^^.#",
    "#.......###...###.......#..^^^^^.#",
    "#.......#...M...#.......#..^M^^^.#",
    "#..+....#.......#.......=..^^^^^.#",
    "#.......##.....##..R....####..####",
    "#..#........+....................#",
    "#3.#...........8.....#....B....4.#",
    "#....................#...........#",
    "##################################",
]

# ── Arena 4: "fallow" -> FALLOW YARD (34x26 = 54.4 x 41.6 m, 8 players) ──
# Asymmetric golden-hour M7 farmstead: gabled NW timber barn, tiled-roof SE
# stone farmhouse, central courtyard well & tractor paddock, and open pine
# orchard flanks on the NE and SW wings.
ARENA_FALLOW = [
    "##################################",
    "#1..#.......5.......#..........2.#",
    "#...#...............#...+..R.....#",
    "#..####=..=###......#........###.#",
    "#..^^^^^^^^^^#...............#####",
    "#..#^^+^^+^^^=...................#",
    "####^^S^^^^^^..............+.....#",
    "#..=^^^^^^^^^.............M......#",
    "#..#^^+^^+^^^=...................#",
    "#..#^^^^^^^^^#...................#",
    "#..####=..=###.....+........##...#",
    "#..............+............#..6.#",
    "#7.#..R........W............#....#",
    "####..........+#+...........####.#",
    "#.............+#+...###==..==###.#",
    "#......+............#^^^^^^^^^^#.#",
    "#...........+.......=^^^^^^^^^^#.#",
    "#...B...............^^^^^+^^^^^#.#",
    "#........M..........^^^^^S^^^^^#.#",
    "#...................=^^^^^^^^^^#.#",
    "#.....+.............#^^R^^^^^^^#.#",
    "#..#........+.......###==..==###.#",
    "#..#..............#..............#",
    "#3.#.......8......#....B.......4.#",
    "#.................#..............#",
    "##################################",
]

# ── Arena 5: "marble" -> MARBLE HALL (30x24 = 48.0 x 38.4 m, 6 players) ──
# Enclosed M8 Ministry Palace interior: full coffered ceiling with skylight
# atrium, freestanding fluted marble columns along the crimson nave, hardwood
# West Presidential Study, and East KRAP Security Room & Archive Gallery.
ARENA_MARBLE = [
    "##############################",
    "#1..#.........5........#...2.#",
    "#...#....+.........+...#.....#",
    "#..###...#..#####..#...###..##",
    "#.........R........B.........#",
    "#..#####=#..........#=#####..#",
    "#..#.....=..........=.....#..#",
    "#..#..+..#..........#.....#..#",
    "#..#.....#..........#..+..#..#",
    "#..=..M...............=...#..#",
    "#..=........+###+.....#...#..#",
    "####..........W.......##=#####",
    "#..#........+###+.........#..#",
    "#..#..+..#..........#..+..#..#",
    "#..#.....=..........=..S..#..#",
    "#..#..S..=..........=.....#..#",
    "#..#.....#..........#..M..#..#",
    "#..#..+..#..........#..+..#..#",
    "#..#####=#..........#=#####..#",
    "#.........B........R.........#",
    "#..###...#..#####..#...###..##",
    "#...#....+.........+...#.....#",
    "#3..#.........6........#...4.#",
    "##############################",
]

# Exclusive 5-map pool for Deathmatch (FFA / TDM)
ARENA_MAPS = {
    "yard": ARENA_YARD,
    "crossfire": ARENA_CROSSFIRE,
    "foundry": ARENA_FOUNDRY,
    "fallow": ARENA_FALLOW,
    "marble": ARENA_MARBLE,
}
# Exclusive 2-map pool for Bomb Defusal (named in English)
DEFUSAL_MAPS = dict(DEFUSAL_ARENAS)

ARENAS = dict(ARENA_MAPS)
ARENAS.update(DEFUSAL_MAPS)

ARENA_MAX_PLAYERS = {
    "yard": 8,
    "crossfire": 4,
    "foundry": 8,
    "fallow": 8,
    "marble": 6,
}
ARENA_MAX_PLAYERS.update(DEFUSAL_MAX_PLAYERS)

MAP_TITLES = {
    "yard": "BORDER RAIL",
    "crossfire": "ROUTE 12",
    "foundry": "PRINT WORKS",
    "fallow": "FALLOW YARD",
    "marble": "MARBLE HALL",
}
MAP_TITLES.update(DEFUSAL_MAP_TITLES)

MAP_SUBTITLES = {
    "yard": "FREIGHT SIDING // SIGNAL HOUSE",
    "crossfire": "HIGHWAY AMBUSH // BORDER TOLL",
    "foundry": "PRESS HALL // CURFEW AVENUE",
    "fallow": "BARN & ORCHARD // LATE DUSK",
    "marble": "MINISTRY NAVE // ENCLOSED PALACE",
}
MAP_SUBTITLES.update(DEFUSAL_MAP_SUBTITLES)

# Authoritative 3D/2D prop placements per canonical arena.
# ``solid=True`` adds the prop's footprint to movement, hitscan3d, and 3D
# blockers so visuals and collision share one source of truth.
# Coordinates ``(tx, ty, tw, th)`` are in tile units; ``h`` is height in m.
MAP_PROPS = {
    "yard": (
        # Four staggered 4x2 freight boxcars replacing '#' blocks on twin tracks
        {"kind": "boxcar", "tx": 11.0, "ty": 4.0, "tw": 4.0, "th": 2.0,
         "h": 3.2, "yaw": 0.0, "solid": False, "color": (104, 52, 46)},
        {"kind": "boxcar", "tx": 23.0, "ty": 4.0, "tw": 4.0, "th": 2.0,
         "h": 3.2, "yaw": 0.0, "solid": False, "color": (66, 78, 62)},
        {"kind": "boxcar", "tx": 10.0, "ty": 19.0, "tw": 4.0, "th": 2.0,
         "h": 3.2, "yaw": 0.0, "solid": False, "color": (56, 70, 84)},
        {"kind": "boxcar", "tx": 18.0, "ty": 19.0, "tw": 4.0, "th": 2.0,
         "h": 3.2, "yaw": 0.0, "solid": False, "color": (108, 60, 48)},
        # Parked KRAP van in the NE freight yard
        {"kind": "mesh", "ref": "krap_van", "tx": 29.0, "ty": 6.5,
         "tw": 2.60, "th": 1.15, "h": 2.55, "yaw": 0.0, "solid": True},
        # Parked IPA army truck in the SE loading bay
        {"kind": "mesh", "ref": "truck_m7", "tx": 30.0, "ty": 18.5,
         "tw": 3.00, "th": 1.26, "h": 2.85, "yaw": 180.0, "solid": True},
        # Signal House gable roof + interior Soviet terminal desk
        {"kind": "pitched_roof", "tx": 20.0, "ty": 11.0, "tw": 8.2, "th": 8.2,
         "h": 4.6, "base_y": 3.2, "ridge_h": 1.45, "yaw": 0.0,
         "style": "metal", "solid": False},
        {"kind": "workstation", "tx": 17.5, "ty": 8.55,
         "tw": 0.70, "th": 0.42, "h": 1.22, "yaw": 180.0, "solid": True},
        # Burning 55-gallon drums warming the snowy rail apron
        {"kind": "fire_barrel", "tx": 12.5, "ty": 11.5,
         "tw": 0.46, "th": 0.46, "h": 0.95, "yaw": 0.0, "solid": True},
        {"kind": "fire_barrel", "tx": 27.5, "ty": 15.5,
         "tw": 0.46, "th": 0.46, "h": 0.95, "yaw": 0.0, "solid": True},
        # Concrete customs watchtower overlooking the east fence
        {"kind": "watchtower", "tx": 37.4, "ty": 11.5,
         "tw": 2.2, "th": 2.2, "h": 8.2, "yaw": 0.0, "solid": False},
    ),
    "crossfire": (
        # Stalled IPA army truck blocking the west highway lane
        {"kind": "mesh", "ref": "truck_m7", "tx": 8.5, "ty": 9.8,
         "tw": 3.00, "th": 1.26, "h": 2.85, "yaw": -7.0, "solid": True},
        # Wrecked sedan on the east highway approach
        {"kind": "mesh", "ref": "car_m2", "tx": 26.5, "ty": 10.8,
         "tw": 2.55, "th": 1.25, "h": 1.52, "yaw": 172.0, "solid": True},
        # KRAP van pulled onto the NE customs shoulder
        {"kind": "mesh", "ref": "krap_van", "tx": 28.5, "ty": 5.5,
         "tw": 2.60, "th": 1.15, "h": 2.55, "yaw": 180.0, "solid": True},
        # North Border Guardhouse roof & interior dispatch desk
        {"kind": "pitched_roof", "tx": 18.0, "ty": 3.0, "tw": 14.2, "th": 4.2,
         "h": 4.5, "base_y": 3.2, "ridge_h": 1.25, "yaw": 0.0,
         "style": "metal", "solid": False},
        {"kind": "workstation", "tx": 13.5, "ty": 1.65,
         "tw": 0.70, "th": 0.42, "h": 1.22, "yaw": 0.0, "solid": True},
        # Cantilevered ROUTE 12 overhead steel toll gantry
        {"kind": "gantry", "tx": 18.0, "ty": 9.5, "tw": 8.2, "th": 8.2,
         "h": 5.6, "yaw": 0.0, "solid": False},
        # South ditch burning drum & roadside Carpathian pines
        {"kind": "fire_barrel", "tx": 10.5, "ty": 15.5,
         "tw": 0.46, "th": 0.46, "h": 0.95, "yaw": 0.0, "solid": True},
        {"kind": "pine", "tx": 6.5, "ty": 17.5,
         "tw": 0.52, "th": 0.52, "h": 6.6, "yaw": 0.0, "solid": True},
        {"kind": "pine", "tx": 24.5, "ty": 16.5,
         "tw": 0.52, "th": 0.52, "h": 6.4, "yaw": 0.0, "solid": True},
        {"kind": "pine", "tx": 27.5, "ty": 17.5,
         "tw": 0.52, "th": 0.52, "h": 6.8, "yaw": 0.0, "solid": True},
    ),
    "foundry": (
        # M3 van parked at the north street loading dock
        {"kind": "mesh", "ref": "m3_van", "tx": 24.5, "ty": 4.5,
         "tw": 2.62, "th": 1.45, "h": 2.55, "yaw": 180.0, "solid": True},
        # Sedan parked N-S along East Curfew Avenue
        {"kind": "mesh", "ref": "car_m2", "tx": 27.0, "ty": 11.0,
         "tw": 1.25, "th": 2.55, "h": 1.52, "yaw": 90.0, "solid": True},
        # Twin rotary newspaper printing presses inside NW Press Hall
        {"kind": "press_machine", "tx": 9.5, "ty": 8.0,
         "tw": 1.80, "th": 2.20, "h": 2.15, "yaw": 0.0, "solid": True},
        {"kind": "press_machine", "tx": 15.5, "ty": 8.0,
         "tw": 1.80, "th": 2.20, "h": 2.15, "yaw": 0.0, "solid": True},
        # SE Dispatch Office workstation
        {"kind": "workstation", "tx": 26.5, "ty": 18.2,
         "tw": 0.70, "th": 0.42, "h": 1.22, "yaw": 0.0, "solid": True},
        # Burning drums in the wet courtyard & east barricade
        {"kind": "fire_barrel", "tx": 5.5, "ty": 19.5,
         "tw": 0.46, "th": 0.46, "h": 0.95, "yaw": 0.0, "solid": True},
        {"kind": "fire_barrel", "tx": 22.5, "ty": 15.5,
         "tw": 0.46, "th": 0.46, "h": 0.95, "yaw": 0.0, "solid": True},
    ),
    "fallow": (
        # Parked tractor near the north paddock gate
        {"kind": "mesh", "ref": "tractor_m7", "tx": 18.0, "ty": 5.5,
         "tw": 2.26, "th": 1.49, "h": 2.50, "yaw": 12.0, "solid": True},
        # Gabled roofs over the NW Timber Barn and SE Stone Farmhouse
        {"kind": "pitched_roof", "tx": 8.5, "ty": 7.0, "tw": 11.4, "th": 8.4,
         "h": 5.0, "base_y": 3.2, "ridge_h": 1.85, "yaw": 0.0,
         "style": "tin", "solid": False},
        {"kind": "pitched_roof", "tx": 26.0, "ty": 18.0, "tw": 12.2, "th": 8.4,
         "h": 4.9, "base_y": 3.2, "ridge_h": 1.65, "yaw": 0.0,
         "style": "tile", "solid": False},
        # Stone courtyard well frame straddling center pillars
        {"kind": "well_roof", "tx": 15.5, "ty": 13.5,
         "tw": 2.4, "th": 2.4, "h": 3.4, "yaw": 0.0, "solid": False},
        {"kind": "collider", "tx": 14.81, "ty": 13.5,
         "tw": 0.14, "th": 0.14, "h": 2.75, "yaw": 0.0, "solid": True},
        {"kind": "collider", "tx": 16.19, "ty": 13.5,
         "tw": 0.14, "th": 0.14, "h": 2.75, "yaw": 0.0, "solid": True},
        # Farmyard burn barrel & five orchard spruce trees
        {"kind": "fire_barrel", "tx": 12.5, "ty": 15.5,
         "tw": 0.46, "th": 0.46, "h": 0.95, "yaw": 0.0, "solid": True},
        {"kind": "pine", "tx": 24.5, "ty": 4.5,
         "tw": 0.52, "th": 0.52, "h": 6.8, "yaw": 0.0, "solid": True},
        {"kind": "pine", "tx": 29.5, "ty": 7.5,
         "tw": 0.52, "th": 0.52, "h": 6.4, "yaw": 0.0, "solid": True},
        {"kind": "pine", "tx": 24.5, "ty": 10.5,
         "tw": 0.52, "th": 0.52, "h": 6.5, "yaw": 0.0, "solid": True},
        {"kind": "pine", "tx": 5.5, "ty": 17.5,
         "tw": 0.52, "th": 0.52, "h": 6.6, "yaw": 0.0, "solid": True},
        {"kind": "pine", "tx": 13.5, "ty": 20.5,
         "tw": 0.52, "th": 0.52, "h": 6.2, "yaw": 0.0, "solid": True},
    ),
    "marble": (
        # Eight freestanding neoclassical marble columns lining the grand nave
        {"kind": "column", "tx": 11.5, "ty": 6.5, "tw": 0.52, "th": 0.52, "h": 4.6, "yaw": 0.0, "solid": True},
        {"kind": "column", "tx": 18.5, "ty": 6.5, "tw": 0.52, "th": 0.52, "h": 4.6, "yaw": 0.0, "solid": True},
        {"kind": "column", "tx": 11.5, "ty": 9.5, "tw": 0.52, "th": 0.52, "h": 4.6, "yaw": 0.0, "solid": True},
        {"kind": "column", "tx": 18.5, "ty": 9.5, "tw": 0.52, "th": 0.52, "h": 4.6, "yaw": 0.0, "solid": True},
        {"kind": "column", "tx": 11.5, "ty": 14.5, "tw": 0.52, "th": 0.52, "h": 4.6, "yaw": 0.0, "solid": True},
        {"kind": "column", "tx": 18.5, "ty": 14.5, "tw": 0.52, "th": 0.52, "h": 4.6, "yaw": 0.0, "solid": True},
        {"kind": "column", "tx": 11.5, "ty": 17.5, "tw": 0.52, "th": 0.52, "h": 4.6, "yaw": 0.0, "solid": True},
        {"kind": "column", "tx": 18.5, "ty": 17.5, "tw": 0.52, "th": 0.52, "h": 4.6, "yaw": 0.0, "solid": True},
        # Twin KRAP security desks in the East Security Room
        {"kind": "workstation", "tx": 22.5, "ty": 6.35,
         "tw": 0.70, "th": 0.42, "h": 1.22, "yaw": 0.0, "solid": True},
        {"kind": "workstation", "tx": 24.8, "ty": 6.35,
         "tw": 0.70, "th": 0.42, "h": 1.22, "yaw": 0.0, "solid": True},
        # Framed state portraits inside West Study & Grand Vestibules
        {"kind": "portrait", "tx": 4.08, "ty": 8.5, "tw": 0.14, "th": 1.2, "h": 1.6, "yaw": 90.0, "solid": False},
        {"kind": "portrait", "tx": 4.08, "ty": 14.5, "tw": 0.14, "th": 1.2, "h": 1.6, "yaw": 90.0, "solid": False},
        {"kind": "portrait", "tx": 14.5, "ty": 4.08, "tw": 1.3, "th": 0.14, "h": 1.6, "yaw": 0.0, "solid": False},
        {"kind": "portrait", "tx": 14.5, "ty": 19.92, "tw": 1.3, "th": 0.14, "h": 1.6, "yaw": 180.0, "solid": False},
    ),
}
MAP_PROPS.update(DEFUSAL_MAP_PROPS)


def maps_for_mode(mode):
    """Exclusive map keys for ``mode``: 2 unique maps for DEFUSAL, 5 for FFA/TDM."""
    if str(mode or "").upper() == "DEFUSAL":
        return list(DEFUSAL_MAP_KEYS)
    return sorted(ARENA_MAPS)

PICKUP_TILES = {
    "R": ("health", 40),
    "B": ("armour", 60),
    "W": ("weapon", P.WPN_OS12),
    "M": ("weapon", P.WPN_K9),
    "S": ("weapon", P.WPN_SHOTGUN),
}


def max_players(map_name):
    """Seat cap for an arena, never below the 2 a match needs."""
    return max(2, int(ARENA_MAX_PLAYERS.get(map_name, 2)))


def map_title(map_name):
    """Human-readable Call of Acaristan location name for a map key."""
    key = (map_name or "yard").lower()
    return MAP_TITLES.get(key, key.upper())


def map_size(map_rows):
    """(cols, rows) in tiles."""
    return (max(len(r) for r in map_rows), len(map_rows))


def is_canonical_map(map_name, map_rows):
    """True only when ``map_rows`` is the registered arena for ``map_name``.

    Guards custom test grids that leave ``map_name='yard'`` at its default so
    canonical vehicle colliders are never injected into synthetic test maps.
    """
    ref = ARENAS.get(map_name)
    if ref is None or map_rows is None:
        return False
    if map_rows is ref:
        return True
    return len(map_rows) == len(ref) and all(a == b for a, b in zip(map_rows, ref))


def props_for(map_name, map_rows=None):
    """Prop records for ``map_name`` (empty for custom non-canonical grids)."""
    if map_rows is not None and not is_canonical_map(map_name, map_rows):
        return ()
    return MAP_PROPS.get(map_name, ())


def build_walls(map_rows):
    """Merge full-height solid wall tiles ('#') into minimal collision rects."""
    cols, rows = map_size(map_rows)
    seen = set()
    walls = []
    for r in range(rows):
        row = map_rows[r]
        for c in range(min(cols, len(row))):
            if row[c] not in SOLID_TILES or (c, r) in seen:
                continue
            width = 0
            while c + width < min(cols, len(row)) and row[c + width] in SOLID_TILES:
                width += 1
            height = 0
            while True:
                nr = r + height
                if nr >= rows:
                    break
                seg = map_rows[nr][c:c + width]
                if len(seg) < width or any(ch not in SOLID_TILES for ch in seg):
                    break
                height += 1
            for rr in range(r, r + height):
                for cc in range(c, c + width):
                    seen.add((cc, rr))
            walls.append(pygame.Rect(c * TILE_SIZE, r * TILE_SIZE,
                                     width * TILE_SIZE, height * TILE_SIZE))
    return walls


def build_cover(map_rows):
    """Waist-high cover rects ('+' tiles) that block movement and low 3D shots."""
    out = []
    for r, row in enumerate(map_rows):
        for c, ch in enumerate(row):
            if ch in PASSABLE_TILES:
                out.append(pygame.Rect(c * TILE_SIZE, r * TILE_SIZE,
                                       TILE_SIZE, TILE_SIZE))
    return out


def build_windows(map_rows):
    """Windowed embrasure rects ('=' tiles): block movement + sill/lintel."""
    out = []
    for r, row in enumerate(map_rows):
        for c, ch in enumerate(row):
            if ch in WINDOW_TILES:
                out.append(pygame.Rect(c * TILE_SIZE, r * TILE_SIZE,
                                       TILE_SIZE, TILE_SIZE))
    return out


def build_canopies(map_rows):
    """Overhead roof/canopy tile coords [(c, r), ...] ('^' tiles)."""
    out = []
    for r, row in enumerate(map_rows):
        for c, ch in enumerate(row):
            if ch in CANOPY_TILES:
                out.append((c, r))
    return out


def build_prop_rects(map_name, map_rows=None):
    """Solid 2D collision rects for anchored vehicles/props."""
    out = []
    for prop in props_for(map_name, map_rows):
        if not prop.get("solid"):
            continue
        w = int(round(prop["tw"] * TILE_SIZE))
        h = int(round(prop["th"] * TILE_SIZE))
        x = int(round((prop["tx"] - prop["tw"] * 0.5) * TILE_SIZE))
        y = int(round((prop["ty"] - prop["th"] * 0.5) * TILE_SIZE))
        out.append(pygame.Rect(x, y, w, h))
    return out


def prop_boxes_3d(map_name, map_rows=None):
    """Solid 3D AABB tuples ``(x0, y0, z0, x1, y1, z1)`` in metres."""
    s = TILE_SIZE * K_3D
    out = []
    for prop in props_for(map_name, map_rows):
        if not prop.get("solid"):
            continue
        kind = prop.get("kind")
        ref = prop.get("ref")
        yaw = float(prop.get("yaw", 0.0)) % 180.0
        cx = prop["tx"] * s
        cz = -prop["ty"] * s
        w_m = prop["tw"] * s
        d_m = prop["th"] * s
        h_m = float(prop["h"])
        if kind == "pine":
            # Match _pine_mesh's 0.46 m trunk; leave open lower air shoot-through.
            hw = 0.24
            out.append((cx - hw, 0.0, cz - hw, cx + hw, min(2.8, h_m * 0.44), cz + hw))
            continue
        if kind == "workstation":
            # Cap at desk surface (0.84 m) so shots clear open air over the desk.
            out.append((cx - w_m * 0.5, 0.0, cz - d_m * 0.5,
                        cx + w_m * 0.5, min(0.84, h_m), cz + d_m * 0.5))
            continue
        if kind == "mesh" and ref == "car_m2":
            # Stepped sedan collider: low hood/trunk chassis + centered cabin.
            hood_h = min(0.86, h_m * 0.58)
            out.append((cx - w_m * 0.5, 0.0, cz - d_m * 0.5,
                        cx + w_m * 0.5, hood_h, cz + d_m * 0.5))
            along_z = (45.0 <= yaw <= 135.0)
            cw = w_m * (0.88 if along_z else 0.46)
            cd = d_m * (0.46 if along_z else 0.88)
            out.append((cx - cw * 0.5, hood_h, cz - cd * 0.5,
                        cx + cw * 0.5, h_m, cz + cd * 0.5))
            continue
        out.append((cx - w_m * 0.5, 0.0, cz - d_m * 0.5,
                    cx + w_m * 0.5, h_m, cz + d_m * 0.5))
    return out


def build_move_walls(map_rows, map_name=None):
    """All movement-blocking 2D rects: walls + waist cover + windows + props."""
    walls = build_walls(map_rows)
    cover = build_cover(map_rows)
    windows = build_windows(map_rows)
    props = build_prop_rects(map_name, map_rows) if map_name else []
    return walls + cover + windows + props


def spawn_points(map_rows):
    """Spawn tile centres in tile order. Empty if the map has none."""
    pts = []
    for r, row in enumerate(map_rows):
        for c, ch in enumerate(row):
            if ch in SPAWN_TILES:
                pts.append((c * TILE_SIZE + TILE_SIZE // 2,
                            r * TILE_SIZE + TILE_SIZE // 2))
    return pts


def pickups(map_rows):
    """Pickup tiles as (x, y, kind, value), in tile order."""
    out = []
    for r, row in enumerate(map_rows):
        for c, ch in enumerate(row):
            entry = PICKUP_TILES.get(ch)
            if entry is None:
                continue
            kind, value = entry
            out.append((c * TILE_SIZE + TILE_SIZE // 2,
                        r * TILE_SIZE + TILE_SIZE // 2,
                        kind, value))
    return out
