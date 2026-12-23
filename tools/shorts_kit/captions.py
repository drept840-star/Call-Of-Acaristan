"""Caption splitting, layout and drawing. Layout is always in 1080x1920 and scaled when drawn."""
from collections import namedtuple
from functools import lru_cache
from pathlib import Path

import pygame

FONT = Path(__file__).resolve().parents[2] / "assets/fonts/Jersey15-Regular.ttf"
GOLD, CREAM, EDGE = (255, 189, 42), (255, 239, 201), (9, 9, 23)
# YouTube draws its own buttons on the right and its title along the bottom.
SAFE = (50, 190, 950, 1530)
CENTRE, BASE, WIDEST = 500, 1395, 880
Cue = namedtuple("Cue", "start end rows")
Row = namedtuple("Row", "text x y size colour")


def split(text, start, end):
    """'One cue/next|two rows' -> cues, timed by how many letters each one has."""
    parts = [p.strip() for p in text.split("/")]
    total, at, out = sum(len(p) for p in parts), start, []
    for p in parts:
        till = at + (end - start) * len(p) / total
        out.append(Cue(at, till, tuple(r.strip() for r in p.split("|"))))
        at = till
    return out


def plain(text):
    return " ".join(text.replace("/", " ").replace("|", " ").replace("!!", "").split())


@lru_cache(None)
def _font(size):
    pygame.font.init()
    return pygame.font.Font(str(FONT), size)


@lru_cache(None)
def width(text, size):
    return min(WIDEST, _font(size).render(text, False, GOLD).get_bounding_rect().width)


def layout(rows, base=BASE):
    """A row starting with !! is a shout. First of two rows is cream, the punch row is gold."""
    out, y = [], base - (120 if any(r.startswith("!!") for r in rows) else 60) * (len(rows) - 1)
    for j, row in enumerate(rows):
        shout = row.startswith("!!")
        text = row[2:] if shout else row
        out.append(Row(text, CENTRE, y, 200 if shout else 132 if len(text) < 13 else 118,
                       CREAM if len(rows) > 1 and j == 0 else GOLD))
        y += 160 if any(r.startswith("!!") for r in rows) else 128
    return out


def rect(rows, base=BASE):
    """Bounding box of a caption, outline included: (left, top, right, bottom)."""
    L = layout(rows, base)
    wide = max(width(r.text, r.size) for r in L)
    return CENTRE - wide / 2 - 12, L[0].y - L[0].size * .36 - 12, CENTRE + wide / 2 + 12, L[-1].y + L[-1].size * .36 + 18


def draw(surface, cue, t, base=BASE):
    k = surface.get_width() / 1080
    pop = 1 + .07 * max(0.0, 1 - abs(t - cue.start - .07) / .09) ** 2
    for r in layout(cue.rows, base):
        size = max(8, round(r.size * k * pop))
        g = _font(size).render(r.text, False, r.colour)
        box = g.get_bounding_rect()
        dark = _font(size).render(r.text, False, EDGE)
        w = min(round(WIDEST * k), box.width)
        fit = (w, round(box.height * w / box.width))
        g, dark = (pygame.transform.scale(s.subsurface(box), fit) for s in (g, dark))
        at = g.get_rect(center=(r.x * k, r.y * k))
        e = max(1, round(9 * k))
        for dx in (-e, 0, e):
            for dy in (-e, 0, e, round(15 * k)):
                surface.blit(dark, at.move(dx, dy))
        surface.blit(g, at)


def srt(cues):
    def tc(t):
        ms = round(1000 * t)
        return f"00:{ms // 60000:02}:{ms // 1000 % 60:02},{ms % 1000:03}"
    return "".join(f"{i}\n{tc(c.start)} --> {tc(c.end)}\n" + "\n".join(r.removeprefix("!!") for r in c.rows) + "\n\n"
                   for i, c in enumerate(cues, 1))
