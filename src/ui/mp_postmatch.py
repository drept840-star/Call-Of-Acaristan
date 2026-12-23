"""Postmatch dossier: final-beat overlay, scoreboard ledger, map voting.

Pure presentation. This module imports no mission/netcode code - every fact
arrives as plain dicts/lists from MatchScreen - which keeps it inside the
shared->mission boundary baseline and makes the whole card drawable from a
headless test. Callers own state and events; this only draws and returns
the rects it drew so the caller can dispatch clicks.
"""

import pygame

from ui import kit

ACCENT = (255, 176, 64)
TEXT = (232, 228, 216)
DIM = (152, 148, 136)
GREEN = (140, 220, 160)
RED = (255, 96, 96)
GLASS = (10, 12, 16, 196)
EDGE = (58, 48, 36)

BEAT_SECONDS = 0.6       # final-moment banner before the full dossier
SLIDE_SECONDS = 0.45
SLIDE_DELAY = 0.3        # panel starts sliding while the beat is still up
_GLASS_CACHE = {}


def _font(size, bold=False):
    return kit.font(int(size), "display" if bold else "regular")


def _text(surface, x, y, label, size=12, color=TEXT, bold=False, center=False):
    img = _font(size, bold).render(str(label), True, color)
    if center:
        x -= img.get_width() // 2
    surface.blit(img, (int(x), int(y)))
    return img


def _glass(size):
    s = _GLASS_CACHE.get(size)
    if s is None:
        if len(_GLASS_CACHE) > 16:
            _GLASS_CACHE.pop(next(iter(_GLASS_CACHE)))
        s = pygame.Surface(size, pygame.SRCALPHA)
        s.fill(GLASS)
        pygame.draw.line(s, (255, 255, 255, 36), (0, 0), (size[0], 0))
        _GLASS_CACHE[size] = s
    return s


def _ease(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def beat_progress(age_s, reduced_motion=False):
    """0..1 entry progress for the dossier slide-in. Reduced motion is
    instant (no slide), and the beat banner still shows briefly frozen."""
    if reduced_motion:
        return 1.0
    return _ease((float(age_s or 0.0) - SLIDE_DELAY) / SLIDE_SECONDS)


def beat_active(age_s, reduced_motion=False):
    """True during the final-moment header beat (banner only, no buttons)."""
    return (not reduced_motion) and float(age_s or 0.0) < BEAT_SECONDS


def tally_votes(votes_by_pid, candidates):
    """{map_key: count} over valid candidates only. Pure/host-shared."""
    cands = [c for c in (candidates or ()) if isinstance(c, str) and c]
    tally = {c: 0 for c in cands}
    for vote in (votes_by_pid or {}).values():
        if vote in tally:
            tally[vote] += 1
    return tally


def resolve_map_vote(votes_by_pid, candidates, current):
    """Winning map key: most votes, ties broken by candidate order, and no
    votes at all keeps the current map. Deterministic on every peer."""
    cands = [c for c in (candidates or ()) if isinstance(c, str) and c]
    if not cands:
        return current
    tally = tally_votes(votes_by_pid, cands)
    best = max(cands, key=lambda c: tally.get(c, 0))
    if tally.get(best, 0) <= 0:
        return current if current in cands else cands[0]
    return best


def play_postmatch_audio(won=None):
    """Victory/defeat sting. Never raises (headless tests, muted builds)."""
    try:
        from core.config import audio
        if won is False:
            audio.play("mission_complete", volume=0.22)
        else:
            audio.play("mission_complete", volume=0.5)
    except Exception:
        pass


def _int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _name(state, pid):
    names = state.get("names") or {}
    return str(names.get(str(pid), names.get(pid, "PLAYER %d" % _int(pid))))


def draw_postmatch(surface, state, title="", subtitle="", title_color=TEXT,
                   age_s=0.0, reduced_motion=False, local_id=0,
                   payout=None, breakdown=None, map_votes=None,
                   vote_candidates=(), my_vote="", is_host=False,
                   intermission_left=None):
    """Draw the postmatch dossier. Returns {key: pygame.Rect} click targets:
    "vote:<map>", "rematch", "lobby", "deploy".

    ``state`` is the host's match-state dict (scoreboard/names/teams/
    telemetry/plants/defuses). ``breakdown`` is arena.payout_breakdown's
    dict; ``payout`` the legacy tuple, used only when no breakdown given.
    """
    state = state or {}
    rects = {}
    w, h = surface.get_width(), surface.get_height()
    prog = beat_progress(age_s, reduced_motion)
    panel_w = max(300, min(470, w - 48))
    panel_h = max(320, min(560, h - 48))
    slide = int((1.0 - prog) * 72)
    px = w - panel_w - 18 + slide
    py = max(12, (h - panel_h) // 2)

    # Final-beat banner: a stark header band over the live aftermath while
    # the panel slides in. With reduced motion there is no beat phase.
    if beat_active(age_s, reduced_motion):
        bw = max(320, min(640, w - 96))
        bx = (w - bw) // 2
        by = max(18, h // 8)
        band = pygame.Rect(bx, by, bw, 92)
        surface.blit(_glass(band.size), band.topleft)
        pygame.draw.rect(surface, EDGE, band, 1)
        pygame.draw.rect(surface, title_color, (bx, by, bw, 3))
        _text(surface, band.centerx, by + 14, title or "ROUND OVER", 34,
              title_color, bold=True, center=True)
        _text(surface, band.centerx, by + 58, subtitle, 12, DIM, center=True)
        return rects

    panel = pygame.Rect(px, py, panel_w, panel_h)
    surface.blit(_glass(panel.size), panel.topleft)
    pygame.draw.rect(surface, EDGE, panel, 1)
    pygame.draw.rect(surface, title_color, (px, py, panel_w, 3))
    lx = px + 16
    rx = px + panel_w - 16
    y = py + 12
    _text(surface, lx, y, "// FINAL RESULT //", 10, ACCENT, bold=True)
    y += 18
    _text(surface, lx, y, title or "ROUND OVER", 30, title_color, bold=True)
    y += 38
    bits = [str(subtitle)] if subtitle else []
    map_name = state.get("map_name") or ""
    if map_name:
        bits.append(str(map_name).upper().replace("_", " "))
    if intermission_left is not None:
        bits.append("NEXT IN %ds" % max(0, int(intermission_left)))
    if bits:
        _text(surface, lx, y, "  //  ".join(bits), 11, DIM)
        y += 18
    y += 4
    pygame.draw.line(surface, EDGE, (lx, y), (rx, y), 1)
    y += 8

    # Scoreboard cards: rank, name, team tag, K / HS / BEST / DMG (+PL/DF).
    tele = state.get("telemetry") or {}
    df = state.get("defusal") or {}
    plants = state.get("plants") or df.get("plants") or {}
    defuses = state.get("defuses") or df.get("defuses") or {}
    teams = state.get("teams") or {}
    board = list(state.get("scoreboard") or ())[:8]
    headers = "K  HS BEST DMG"
    if plants or defuses:
        headers += "  PL DF"
    _himg = _font(9, True).render(headers, True, DIM)
    surface.blit(_himg, (rx - _himg.get_width(), y))
    y += 16
    for rank, row in enumerate(board):
        try:
            pid, kills, deaths = int(row[0]), int(row[1]), int(row[2])
        except (TypeError, ValueError, IndexError):
            continue
        mine = pid == _int(local_id)
        if mine:
            pygame.draw.rect(surface, (46, 32, 8),
                             (lx - 6, y - 3, panel_w - 20, 20))
        t = tele.get(str(pid), tele.get(pid, {})) or {}
        trail = ""
        if plants or defuses:
            trail = "  %d %d" % (_int(plants.get(str(pid), 0)),
                                 _int(defuses.get(str(pid), 0)))
        label = "%d. %s" % (rank + 1, _name(state, pid)[:16])
        _text(surface, lx, y, label, 12, ACCENT if mine else TEXT, bold=mine)
        stats = "%d  %d %d %d%s" % (kills, _int(t.get("hs")), _int(t.get("best")),
                                    _int(t.get("dmg")), trail)
        img = _font(11).render(stats, True, TEXT if mine else DIM)
        surface.blit(img, (rx - img.get_width(), y + 1))
        y += 20
    if not board:
        _text(surface, lx, y, "NO RECORDED RESULT", 11, DIM)
        y += 20
    y += 6

    # Acaribucks ledger (itemised when a breakdown is supplied).
    pygame.draw.line(surface, EDGE, (lx, y), (rx, y), 1)
    y += 8
    _text(surface, lx, y, "ACARIBUCKS LEDGER", 10, ACCENT, bold=True)
    y += 17
    lines = []
    if isinstance(breakdown, dict) and breakdown:
        if breakdown.get("base"):
            lines.append(("BASE", _int(breakdown.get("base"))))
        if breakdown.get("kill_pay"):
            lines.append(("KILLS x%d" % _int(breakdown.get("kills")),
                          _int(breakdown.get("kill_pay"))))
        if breakdown.get("win_pay"):
            lines.append(("ROUND WIN", _int(breakdown.get("win_pay"))))
        if breakdown.get("place_pay"):
            lines.append(("PLACEMENT", _int(breakdown.get("place_pay"))))
        total = _int(breakdown.get("amount"))
    elif payout:
        total = _int(payout[0]) if len(payout) > 0 else 0
        lines.append(("ROUND RESULT", total))
    else:
        total = 0
    if not lines:
        _text(surface, lx, y, "NO PAYOUT - NO RESULT", 11, DIM)
        y += 16
    for label, value in lines:
        _text(surface, lx, y, label, 11, DIM)
        amt = "+%d" % value
        img = _font(11, True).render(amt, True, ACCENT)
        surface.blit(img, (rx - img.get_width(), y))
        y += 16
    if lines:
        _text(surface, lx, y, "TOTAL", 11, TEXT, bold=True)
        img = _font(12, True).render("+%d" % total, True, ACCENT)
        surface.blit(img, (rx - img.get_width(), y))
        y += 20
    y += 4

    # Map voting: one chip per candidate with the live tally.
    tally = map_votes or {}
    cands = [c for c in (vote_candidates or ()) if isinstance(c, str) and c]
    if cands:
        pygame.draw.line(surface, EDGE, (lx, y), (rx, y), 1)
        y += 8
        _text(surface, lx, y, "NEXT MAP VOTE", 10, ACCENT, bold=True)
        y += 18
        chip_w = max(96, (panel_w - 40) // min(3, len(cands)))
        for i, cand in enumerate(cands[:6]):
            cx = lx + (i % 3) * (chip_w + 6)
            cy = y + (i // 3) * 28
            if cy + 24 > py + panel_h - 64:
                break
            rect = pygame.Rect(cx, cy, chip_w, 24)
            picked = cand == my_vote
            pygame.draw.rect(surface, (36, 27, 13) if picked else (14, 15, 18), rect)
            pygame.draw.rect(surface, ACCENT if picked else EDGE, rect, 1)
            label = "%s [%d]" % (str(cand).upper().replace("_", " ")[:14],
                                 _int(tally.get(cand, tally.get(str(cand), 0))))
            _text(surface, rect.centerx, cy + 6, label, 10,
                  ACCENT if picked else TEXT, center=True)
            rects["vote:%s" % cand] = rect
        y += ((min(len(cands), 6) + 2) // 3) * 28 + 4

    # Host / participant actions along the panel foot.
    btn_y = py + panel_h - 44
    half = (panel_w - 40) // 2
    if is_host:
        deploy = pygame.Rect(lx, btn_y, half, 30)
        lobby = pygame.Rect(lx + half + 8, btn_y, half, 30)
        for rect, label, key in ((deploy, "DEPLOY NOW", "deploy"),
                                 (lobby, "RETURN TO LOBBY", "lobby")):
            pygame.draw.rect(surface, (36, 27, 13), rect)
            pygame.draw.rect(surface, ACCENT, rect, 1)
            _text(surface, rect.centerx, btn_y + 9, label, 11, ACCENT,
                  bold=True, center=True)
            rects[key] = rect
    else:
        rematch = pygame.Rect(lx, btn_y, half, 30)
        lobby = pygame.Rect(lx + half + 8, btn_y, half, 30)
        for rect, label, key in ((rematch, "REMATCH", "rematch"),
                                 (lobby, "RETURN TO LOBBY", "lobby")):
            pygame.draw.rect(surface, (14, 15, 18), rect)
            pygame.draw.rect(surface, EDGE, rect, 1)
            _text(surface, rect.centerx, btn_y + 9, label, 11, TEXT,
                  bold=True, center=True)
            rects[key] = rect
    return rects
