"""Two unique, exclusive Bomb Defusal maps (named in English).

These two theatres are handcrafted 3-lane CS2-style defusal layouts with
Attacker spawns (1-4, South), Defender spawns (5-8, North), Bomb Site A ('A'),
Bomb Site B ('B'), Mid connectors, embrasure sightlines ('='), and zero
opposing spawn line-of-sight.

They are playable ONLY in Bomb Defusal (hidden from FFA/TDM).
"""
import pygame

from core.config import TILE_SIZE

# ── Defusal Map 1: "north_customs" -> NORTH CUSTOMS (56x38 = 89.6 x 60.8 m) ──
# Cold night border customs yard under orange sodium floodlights and snow:
#   - Site A (West): Covered Customs Shed / Weighbridge + A-Long army truck
#   - Site B (East): Twin-track Rail Siding framed by staggered freight boxcars
#   - Mid: Central Checkpoint Guardhouse with embrasure windows & split lanes
ARENA_NORTH_CUSTOMS = [
    "########################################################",
    "#......................................................#",
    "#...........5.......6..............7.......8...........#",
    "#......................................................#",
    "#......+...................##...................+......#",
    "######....###############......###############....######",
    "#......................#........#......................#",
    "#..#...................#........#...................#..#",
    "#..#...###########.....=........=.....#####.......##...#",
    "#..#...#.........#.....#........#.....#...........##...#",
    "#..#...#..+......=....................=.....+.....##...#",
    "#..#.....AAAAAA.........................BBBBBB....##...#",
    "#..#.....AAAAAA.........................BBBBBB....##...#",
    "#..#.....AAAAAA..=.....#........#.......BBBBBB.........#",
    "#..#.....AAAAAA..#.....#..####..#.....#.BBBBBB....+....#",
    "#..#...#....+....#.....#..#^^#..#.....#..#####.........#",
    "#..#...#####..####........=^^=........#................#",
    "#..........#..............=^^=..............#..........#",
    "#....+.....#........#.....#^^#.....#........#.....##...#",
    "#..........#........#.....####.....#........#.....##...#",
    "#..#####...####..####..............####..####.....##...#",
    "#.................................................##...#",
    "#......+.............####......####...............##...#",
    "#....................#............#........+...........#",
    "#..#####...............................................#",
    "#..............+........................+..............#",
    "#..........##............######............##..........#",
    "#..........#.............#....#.............#..........#",
    "#......+........................................+......#",
    "#..............#####................#####..............#",
    "#......................................................#",
    "#......................#........#......................#",
    "######....###############......###############....######",
    "#......+...................##...................+......#",
    "#......................................................#",
    "#...........1.......2..............3.......4...........#",
    "#......................................................#",
    "########################################################",
]

# ── Defusal Map 2: "press_house" -> PRESS HOUSE (56x38 = 89.6 x 60.8 m) ──────
# Rainy dusk print & broadcast complex (indoor industrial hall + wet yard):
#   - Site A (West): Grand Indoor Rotary Press Hall with triple printing presses
#   - Site B (East): Rain-slicked Loading Yard with KRAP van & curfew street cover
#   - Mid: Colonnaded Marble Atrium connecting Press Hall and Loading Yard
ARENA_PRESS_HOUSE = [
    "########################################################",
    "#......................................................#",
    "#...........5.......6..............7.......8...........#",
    "#......................................................#",
    "#......+...................##...................+......#",
    "######....###############......###############....######",
    "#......................#........#......................#",
    "#..#####..########.....#........#......................#",
    "#..#^^^^^^^^^^^^^#.....=........=.....#####....#####...#",
    "#..#^^^^^^^^^^^^^#....................#............#...#",
    "#..#^^^..+^^^^^^^=....................=.....+......#...#",
    "#..#^^^AAAAAA^^^^#......................BBBBBB.....#...#",
    "#..#^^^AAAAAA^^^^.......................BBBBBB.....#...#",
    "#..#^^^AAAAAA^^^^.......................BBBBBB..+..#...#",
    "#..#^^^AAAAAA^^^^=.....#........#.....#.BBBBBB.....#...#",
    "#..#^^^^^^^^^^^^^#.....#..####..#.....#...#####....#...#",
    "#..#^^^^^^^^^^^^^#........#..#........#................#",
    "#..#^^^^^^^^^^^^^=........#..#........=................#",
    "#..#^^^^^^^^^^^^^=........#..#........=.....+..........#",
    "#..#^^^^^^^^^^^^^#........####........#.........####...#",
    "#..#^^^^^^^^^^^^^#....................#................#",
    "#..#####....######.....#........#.....#####....#####...#",
    "#......................#........#......................#",
    "#..#####.............###........###...............+....#",
    "#....................#............#....................#",
    "#.............+.........................####...........#",
    "#..........####..........######........................#",
    "#........................#....#.............#....+.....#",
    "#....+.............###......................#..........#",
    "#..................#...........#####...................#",
    "#......................................................#",
    "#......................#........#......................#",
    "######....###############......###############....######",
    "#......+...................##...................+......#",
    "#......................................................#",
    "#...........1.......2..............3.......4...........#",
    "#......................................................#",
    "########################################################",
]

DEFUSAL_MAP_KEYS = ("north_customs", "press_house")

DEFUSAL_ARENAS = {
    "north_customs": ARENA_NORTH_CUSTOMS,
    "press_house": ARENA_PRESS_HOUSE,
}

DEFUSAL_MAX_PLAYERS = {
    "north_customs": 8,
    "press_house": 8,
}

DEFUSAL_MAP_TITLES = {
    "north_customs": "NORTH CUSTOMS",
    "press_house": "PRESS HOUSE",
}

DEFUSAL_MAP_SUBTITLES = {
    "north_customs": "SITE A SHED // SITE B RAIL SIDING",
    "press_house": "SITE A PRESS HALL // SITE B LOADING YARD",
}

DEFUSAL_MAP_PROPS = {
    "north_customs": (
        # Twin east rail siding freight boxcars replacing '#' at cols 50..51
        {"kind": "boxcar", "tx": 51.0, "ty": 10.5, "tw": 2.0, "th": 5.0,
         "h": 3.2, "yaw": 90.0, "solid": False, "color": (106, 54, 46)},
        {"kind": "boxcar", "tx": 51.0, "ty": 20.5, "tw": 2.0, "th": 5.0,
         "h": 3.2, "yaw": 90.0, "solid": False, "color": (64, 78, 62)},
        # Overhead metal roof covering Site A Customs Shed
        {"kind": "pitched_roof", "tx": 12.5, "ty": 12.5, "tw": 11.4, "th": 9.2,
         "h": 4.8, "base_y": 3.2, "ridge_h": 1.55, "yaw": 0.0,
         "style": "metal", "solid": False},
        # Mid Checkpoint Guardhouse gabled roof
        {"kind": "pitched_roof", "tx": 28.0, "ty": 17.0, "tw": 4.4, "th": 6.2,
         "h": 4.4, "base_y": 3.2, "ridge_h": 1.15, "yaw": 0.0,
         "style": "metal", "solid": False},
        # Parked IPA army truck on A-Long snow approach (open tiles cols 2..8, rows 25..27)
        {"kind": "mesh", "ref": "truck_m7", "tx": 4.8, "ty": 26.2,
         "tw": 3.00, "th": 1.26, "h": 2.85, "yaw": 0.0, "solid": True},
        # Parked KRAP van on B-Main freight apron (open tiles cols 44..51, rows 25..28)
        {"kind": "mesh", "ref": "krap_van", "tx": 47.5, "ty": 26.2,
         "tw": 2.60, "th": 1.15, "h": 2.55, "yaw": 180.0, "solid": True},
        # Parked patrol sedan in north-west customs yard
        {"kind": "mesh", "ref": "car_m2", "tx": 13.5, "ty": 6.8,
         "tw": 2.55, "th": 1.25, "h": 1.52, "yaw": 0.0, "solid": True},
        # Burn barrels warming the snowy approaches
        {"kind": "fire_barrel", "tx": 15.5, "ty": 21.5,
         "tw": 0.46, "th": 0.46, "h": 0.95, "yaw": 0.0, "solid": True},
        {"kind": "fire_barrel", "tx": 40.5, "ty": 21.5,
         "tw": 0.46, "th": 0.46, "h": 0.95, "yaw": 0.0, "solid": True},
        {"kind": "fire_barrel", "tx": 21.5, "ty": 29.5,
         "tw": 0.46, "th": 0.46, "h": 0.95, "yaw": 0.0, "solid": True},
        {"kind": "fire_barrel", "tx": 34.5, "ty": 29.5,
         "tw": 0.46, "th": 0.46, "h": 0.95, "yaw": 0.0, "solid": True},
        # Perimeter border watchtowers outside east & west fences
        {"kind": "watchtower", "tx": 57.5, "ty": 18.5,
         "tw": 2.2, "th": 2.2, "h": 8.8, "yaw": 0.0, "solid": False},
        {"kind": "watchtower", "tx": -1.5, "ty": 12.5,
         "tw": 2.2, "th": 2.2, "h": 8.6, "yaw": 0.0, "solid": False},
    ),
    "press_house": (
        # Triple rotary printing presses inside Site A Press Hall
        {"kind": "press_machine", "tx": 6.5, "ty": 18.0,
         "tw": 1.70, "th": 2.10, "h": 2.15, "yaw": 0.0, "solid": True},
        {"kind": "press_machine", "tx": 12.5, "ty": 18.0,
         "tw": 1.70, "th": 2.10, "h": 2.15, "yaw": 0.0, "solid": True},
        {"kind": "press_machine", "tx": 13.8, "ty": 9.4,
         "tw": 1.90, "th": 1.50, "h": 2.15, "yaw": 90.0, "solid": True},
        # Pitched skylight roof over Site A Press Hall
        {"kind": "pitched_roof", "tx": 10.5, "ty": 14.5, "tw": 15.4, "th": 15.4,
         "h": 5.1, "base_y": 3.2, "ridge_h": 1.85, "yaw": 0.0,
         "style": "metal", "solid": False},
        # Six freestanding fluted columns lining the Marble Atrium
        {"kind": "column", "tx": 21.5, "ty": 10.5,
         "tw": 0.52, "th": 0.52, "h": 4.2, "yaw": 0.0, "solid": True},
        {"kind": "column", "tx": 34.5, "ty": 10.5,
         "tw": 0.52, "th": 0.52, "h": 4.2, "yaw": 0.0, "solid": True},
        {"kind": "column", "tx": 21.5, "ty": 17.5,
         "tw": 0.52, "th": 0.52, "h": 4.2, "yaw": 0.0, "solid": True},
        {"kind": "column", "tx": 34.5, "ty": 17.5,
         "tw": 0.52, "th": 0.52, "h": 4.2, "yaw": 0.0, "solid": True},
        {"kind": "column", "tx": 21.5, "ty": 25.5,
         "tw": 0.52, "th": 0.52, "h": 4.2, "yaw": 0.0, "solid": True},
        {"kind": "column", "tx": 34.5, "ty": 25.5,
         "tw": 0.52, "th": 0.52, "h": 4.2, "yaw": 0.0, "solid": True},
        # Parked KRAP van in Site B Loading Yard (east lot)
        {"kind": "mesh", "ref": "krap_van", "tx": 48.0, "ty": 23.0,
         "tw": 2.60, "th": 1.15, "h": 2.55, "yaw": 180.0, "solid": True},
        # Parked M3 van in west Press Alley loading dock
        {"kind": "mesh", "ref": "m3_van", "tx": 6.5, "ty": 26.5,
         "tw": 2.62, "th": 1.45, "h": 2.55, "yaw": 0.0, "solid": True},
        # Parked sedan on south-east curfew avenue
        {"kind": "mesh", "ref": "car_m2", "tx": 49.0, "ty": 29.8,
         "tw": 2.55, "th": 1.25, "h": 1.52, "yaw": 0.0, "solid": True},
        # Burn barrels in wet alleys & loading yard
        {"kind": "fire_barrel", "tx": 15.5, "ty": 29.5,
         "tw": 0.46, "th": 0.46, "h": 0.95, "yaw": 0.0, "solid": True},
        {"kind": "fire_barrel", "tx": 40.5, "ty": 27.5,
         "tw": 0.46, "th": 0.46, "h": 0.95, "yaw": 0.0, "solid": True},
        # Broadcast workstation in North Reception
        {"kind": "workstation", "tx": 28.0, "ty": 1.8,
         "tw": 0.70, "th": 0.42, "h": 1.22, "yaw": 0.0, "solid": True},
    ),
}

ATTACKER_SPAWN_TILES = "1234"
DEFENDER_SPAWN_TILES = "5678"
SITE_TILES = ("A", "B")


def site_rects(map_rows):
    """Return ``{'A': [pygame.Rect, ...], 'B': [pygame.Rect, ...]}`` for plant tiles."""
    out = {"A": [], "B": []}
    for r, row in enumerate(map_rows or ()):
        for c, ch in enumerate(row):
            if ch in out:
                out[ch].append(pygame.Rect(c * TILE_SIZE, r * TILE_SIZE,
                                           TILE_SIZE, TILE_SIZE))
    return out


def site_bounds(map_rows):
    """Return ``{'A': pygame.Rect, 'B': pygame.Rect}`` union bounding box per site."""
    rects = site_rects(map_rows)
    out = {}
    for k, lst in rects.items():
        if lst:
            box = lst[0].copy()
            for r in lst[1:]:
                box.union_ip(r)
            out[k] = box
    return out


def site_centers(map_rows):
    """Return ``{'A': (cx, cy), 'B': (cx, cy)}`` in sim px."""
    return {k: (float(r.centerx), float(r.centery))
            for k, r in site_bounds(map_rows).items()}


def site_at(map_rows, x, y, pad=18.0):
    """Return ``'A'`` or ``'B'`` when ``(x, y)`` is inside a plant site, else None."""
    for name, box in site_bounds(map_rows).items():
        if (box.left - pad <= x <= box.right + pad
                and box.top - pad <= y <= box.bottom + pad):
            return name
    return None


def team_spawns(map_rows):
    """Return ``(attacker_spawns, defender_spawns)`` in sim px."""
    atk, dfn = [], []
    for r, row in enumerate(map_rows or ()):
        for c, ch in enumerate(row):
            pt = (c * TILE_SIZE + TILE_SIZE // 2, r * TILE_SIZE + TILE_SIZE // 2)
            if ch in ATTACKER_SPAWN_TILES:
                atk.append(pt)
            elif ch in DEFENDER_SPAWN_TILES:
                dfn.append(pt)
    return atk, dfn


def buy_zone_rect(map_rows, is_attacker):
    """Generous spawn buy-zone rectangle for Attackers (South) or Defenders (North)."""
    atk, dfn = team_spawns(map_rows)
    pts = atk if is_attacker else dfn
    if not pts:
        return pygame.Rect(0, 0, 99999, 99999)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    pad_x = TILE_SIZE * 4
    pad_y = TILE_SIZE * 2
    return pygame.Rect(int(min(xs) - pad_x), int(min(ys) - pad_y),
                       int(max(xs) - min(xs) + pad_x * 2),
                       int(max(ys) - min(ys) + pad_y * 2))


def in_buy_zone(map_rows, is_attacker, x, y):
    return buy_zone_rect(map_rows, is_attacker).collidepoint(int(x), int(y))
