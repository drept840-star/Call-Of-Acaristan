"""Architectural additions baked with the original M8 sets."""
from engine3d import Mesh, box, quad_xz
from engine3d.core import rot_y

# Both panels feed the same shutters. Either balcony works.
PANEL_X = 12.30
PANEL_Z = 11.5
GOLD = (193, 148, 72)
OAK = (65, 36, 30)
BRASS = (137, 95, 46)
BLUE = (25, 39, 61)
CREAM = (191, 183, 162)


def gallery(m):
    """Gallery of state. All panels sit flush with the existing balcony walls."""
    from .duty import mansion_props  # lazy: cast portrait material
    for side in (-1, 1):
        cx = side*10.2
        m.add(quad_xz(cx-1.25, 1, cx+1.25, 26.1, 5.225, (88, 23, 24), layer=2, seg=2))
        for offset in (-1.17, 1.17):
            m.add(quad_xz(cx+offset-0.045, 1, cx+offset+0.045, 26.1, 5.235, GOLD, layer=2, seg=2))
        for i in range(8):
            z = 2.5+i*3
            m.add(box(0.065, 3.48, 2.94, OAK, center=(12.41*side, 7, z)))
            for h in (5.5, 6.05, 8.44):
                m.add(box(0.09, 0.06, 2.95, BRASS, center=(12.35*side, h, z)))
            for x in (8.53, 12.21):
                m.add(box(0.17, 0.17, 0.17, GOLD, center=(side*x, 8.56, z)))
            m.add(box(3.9, 0.14, 0.17, BRASS, center=(side*10.36, 8.66, z)))
            if i == 3:
                m.add(box(0.17, 1.22, 0.86, BLUE, center=(side*PANEL_X, 6.55, z)))
                for j in range(5):
                    m.add(box(0.095, 0.045, 0.51, GOLD,
                              center=(side*12.18, 6.22+j*0.095, z)))
                m.add(box(0.08, 0.18, 0.5, (238, 79, 40), center=(side*12.18, 6.88, z)))
            elif i % 2:
                m.add(mansion_props.president_portrait(1.13, 1.57, (57, 48, 37)),
                      rot_y(side*90), (side*12.34, 7.19, z))
            else:
                m.add(box(0.08, 2.25, 1.06, BLUE, center=(side*12.32, 7.2, z)))
                for h in (6.2, 8.19):
                    m.add(box(0.11, 0.045, 1.06, GOLD, center=(side*12.27, h, z)))
                m.add(box(0.15, 0.41, 0.41, GOLD, center=(side*12.26, 7.29, z)))
        # Gilt beams support the state portrait over the lower promenade.
        m.add(box(3.5, 0.16, 0.24, BRASS, center=(side*5.2, 8.53, 17.4)))
    for x in (-6.22, -3.98):
        m.add(box(0.035, 0.42, 0.035, GOLD, center=(x, 8.32, 17.4)))


PILLARS = tuple((x, z) for x in (-48.2, -37.2, -30.4) for z in (12.2, 18.9))


def toll_hall(r):
    """Walk-through covered lanes. Span between booths above the traffic envelope."""
    m = Mesh()
    steel, fascia, edge = (47, 60, 67), (28, 72, 75), (202, 177, 110)
    for z in (12.2, 18.9):
        m.add(box(19, 0.32, 0.32, steel, center=(-39, 5.3, z), seg=2))
        for x in (-47, -42, -37, -32):
            if x == -42 and z == 12.2:
                continue  # hinged signal, animated by director
            m.add(box(3.76, 0.86, 0.15, fascia, center=(x, 4.77, z)))
            m.add(box(3.8, 0.065, 0.17, edge, center=(x, 4.37, z)))
            for j in range(5):
                for side in (-1, 1):
                    m.add(box(0.085, 0.085, 0.06, (182, 231, 207),
                              center=(x+side*j*0.08, 4.56+j*0.078, z-0.103)))
    for x in (-48, -43, -38, -33, -30):
        m.add(box(0.18, 0.42, 6.9, steel, center=(x, 5.51, 15.55)))
        m.add(box(0.14, 0.07, 4.8, CREAM, center=(x, 5.26, 15.55)))
    m.add(box(19.2, 0.12, 7.25, steel, center=(-39, 5.77, 15.55), seg=2))
    for x, z in PILLARS:
        m.add(box(0.35, 5.3, 0.35, steel, center=(x, 2.65, z)))
        for h in (0.4, 0.76, 1.12, 4.15):
            m.add(box(0.38, 0.12, 0.38, edge, center=(x, h, z)))
    for x in (-46, -41, -36, -32):
        for z in range(8, 24, 3):
            m.add(quad_xz(x-0.055, z, x+0.055, z+1.6, 0.038, edge, layer=1))
    r.bake(m)
