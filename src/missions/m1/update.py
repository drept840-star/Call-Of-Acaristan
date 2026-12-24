"""Split from mission.py - see mission.py (shim) for the map."""
"""Mission 1B gameplay: warehouse infiltrate/firefight/escape."""
import math
from engine.core import LEGACY_RNG as _rng_legacy  # RPE6 R6: named 'legacy' rng stream
import time
import pygame
from core.config import (C_BIRIBEL, C_BLOOD, C_TERMINAL, DOOR_INTERACT_RANGE, DOOR_OPEN_RANGE, ENEMY_DAMAGE, HEIGHT, Particle, SPEAKER_COLORS, TILE_SIZE, WIDTH, audio, get_scaled_mouse)
from entities.art_cache import get_blood_decal, get_glow, get_shadow
from entities.enemy_ai import Enemy, enemy_hear_shot
from entities import corpse
from core.state import STATE
from game import topdown3d as td
from ui.hud import MiniMap, draw_objective_panel, draw_pinned_radio
from entities.player import Player, resolve_melee
from core.interactions import (
    Door,
    trigger_alarm_early,
    trigger_radio_chatter,
)
import game.dialogues as _dialogues  # RPE6 P7: radio line text from m1.radio
from entities.weapons import (
    FireZone,
    update_molotovs,
    spawn_molotov_fire as _spawn_molotov_fire,
    _wall_blocks_line,
    MOLOTOV_RADIUS,
    MOLOTOV_DURATION,
    MOLOTOV_ENEMY_DAMAGE,
    MOLOTOV_PLAYER_DAMAGE,
)
from cutscenes import draw_volkov, draw_commander, draw_biribel
from missions import walking_sim
from fx import effects
from core.camera import update_camera, reset_camera_state, collide_bullet_walls, bullet_path_blocked, draw_bullets
from core.camera import tick_camera_fx, follow_gameplay

from missions.m1.map import _tc, MAP_W, MAP_H, M1_TRIGGERS, M1_BAY_ROW
from missions.m1.roles import role_of, role_step, spawn_role_enemy, spawn_ciocan, ciocan_step
from missions.m1.main import M1_GEORGE_REST, _init_mission_specials, _trigger_civilian_payoff, m1_side_door, settle_breach
from missions.m1.hotwire import _reset_hotwire_minigame
from missions.m1.stealth import stealth_update, takedown_target, do_takedown, update_bricks
from missions.m1.m1_audio import update_m1_music
from engine.core import now_ms as _now_ms  # RPE6 B-001 timebase

def _side_door_breach():
    """First time at the side door: Biribel kicks it in and shoots George. The world
    takes its end state here, so the film (requested only when it can be drawn)
    is presentation and skipping it changes nothing."""
    george = STATE._m1_george
    if george is not None:
        george["pool"] = min(1.0, george["pool"] + 0.003)
        return
    if STATE.player_dead:
        return
    door = m1_side_door()
    px, py = STATE.player.rect.center
    reach = DOOR_INTERACT_RANGE if door.target_open else DOOR_OPEN_RANGE   # E opens it from further out
    if math.hypot(px - door.rect.centerx, py - door.rect.centery) > reach:
        return
    STATE.player.rect.center = door.rect.center
    settle_breach(M1_GEORGE_REST["pool0"])
    STATE._m1_breach_film = td.active_cam() is not None


def debug_jump_to_exfil():
    """Developer helper: jump straight to escape truck with hostiles cleared."""
    if STATE.player is None:
        return
    if STATE.EXFIL_POS is None or STATE.NOTEBOOK_POS is None:
        _init_mission_specials()
    STATE.notebook_collected = True
    STATE.mission_phase = "escape"
    STATE.firefight_triggered = True
    STATE.enemies.clear()
    STATE.bullets.clear()
    STATE.truck_hotwiring = False
    STATE.hotwire_stage = 0
    STATE.hotwire_selected_wire = None
    STATE.hotwire_connections = []
    STATE.hotwire_wrong_attempts = 0
    STATE.hotwire_panel_timer = 0
    if STATE.EXFIL_POS and STATE.player:
        STATE.player.rect.centerx = int(STATE.EXFIL_POS[0] - 42)
        STATE.player.rect.centery = int(STATE.EXFIL_POS[1])
        max_cx = max(0, MAP_W * TILE_SIZE - WIDTH)
        max_cy = max(0, MAP_H * TILE_SIZE - HEIGHT)
        STATE.camera_x = max(0, min(max_cx, STATE.player.rect.centerx - WIDTH // 2))
        STATE.camera_y = max(0, min(max_cy, STATE.player.rect.centery - HEIGHT // 2))
    STATE.floating_texts.append([
        STATE.player.rect.centerx, STATE.player.rect.centery - 60,
        "DEBUG: EXFIL READY", C_TERMINAL, 90,
    ])
    audio.play("terminal_glitch", volume=0.2)
_last_keys = ()

# ── WP6: Volkov standoff (quiet route, section c beat 7) ──
# Legacy fallback for m1.standoff; the dialogue file wins when it loads.
_STANDOFF_LINES = (
    ("VOLKOV", "Easy. I'm a clerk. I count crates."),
    ("BIRIBEL", "Then count to three and walk with me."),
    ("VOLKOV", "Read it before you hand it over!"),
    ("VOLKOV", "The loose page. Read it."),
)
_STANDOFF_SAID_IDX = 2          # standoff_3 speaks the alarm warning (VO_218)
_STANDOFF_SPOT_FRAMES = 28      # K spots them (~0.47 s), then the alarm
_STANDOFF_ESCAPE_FRAMES = 56    # brief camera hold as Volkov clears the bay shutter
_STANDOFF_CAM_EASE = 0.10       # per-frame camera ease during standoff
_VOLKOV_RUN_DOOR_SPEED = 4.6    # px/frame @ 60 fps toward the bay shutter
_VOLKOV_RUN_EXIT_SPEED = 5.2    # px/frame @ 60 fps east along the exterior yard
_VOLKOV_DUST_FRAMES = 6


def _trigger_rect(trigger_id):
    """A zone from M1_TRIGGERS as tile (x, y, w, h), or None."""
    trig = M1_TRIGGERS
    rows = trig.items() if isinstance(trig, dict) else (
        (t.get("id", t.get("name")), t) for t in trig)
    for name, t in rows:
        if name != trigger_id:
            continue
        r = t.get("rect", t.get("zone")) if isinstance(t, dict) else t
        if isinstance(r, dict):
            r = r.get("rect")
        return tuple(r) if r else None
    return None


def _standoff_rect():
    """volkov_standoff zone from M1_TRIGGERS as tile (x, y, w, h), or None."""
    return _trigger_rect("volkov_standoff")


def _in_trigger(trigger_id, rect):
    r = _trigger_rect(trigger_id)
    col, row = rect.centerx // TILE_SIZE, rect.centery // TILE_SIZE
    return bool(r) and r[0] <= col < r[0] + r[2] and r[1] <= row < r[1] + r[3]


# ── WP7: breach waves, CIOCAN, exfil van, bay-door fire, truck smoke ──
# Per wave: spawn tiles and role order; quiet runs take the first 5 / 4 / 0.
_WAVE_SPAWNS = {
    1: ((13, 30), (14, 30), (15, 30), (16, 30), (17, 30), (15, 31)),
    2: ((12, 24), (13, 24), (15, 24), (16, 24)),      # behind the gate (row 25 is wall but col 14)
    3: ((10, 21), (18, 21), (10, 23), (15, 23)),
}
_WAVE_ROLES = {
    1: ("rusher", "cover", "flanker", "cover", "rusher", "cover"),
    2: ("rusher", "cover", "flanker", "cover"),
    3: ("cover", "flanker", "cover", "flanker"),
}
_WAVE_QUIET_COUNT = {1: 5, 2: 4, 3: 0}
_WAVE_NEXT_ALIVE = {1: 2, 2: 1}     # next wave when this many (or fewer) are left
_WAVE_NEXT_FRAMES = 840             # ... or after 14 s
_CIOCAN_TILE = (14, 25)
_VAN_TILE = (27, 31)
_VAN_DROPS = (((25, 30), "rusher"), ((25, 31), "cover"), ((24, 30), "cover"))
_VAN_DROP_FRAMES = 40
_FIRE_SPREAD_FRAMES = 180           # one tile per side every 3 s
_SMOKE_START_FRAMES = 25 * 60
_SMOKE_DPS = 4
_SMOKE_RADIUS = 2 * TILE_SIZE


def _spawn_wave(n):
    if n == 1:
        # The standoff's scripted alarm is still a quiet entry (plan section e).
        STATE.m1_wave_loud = bool(
            (STATE.stealth_failed or not STATE.quiet_entry)
            and not getattr(STATE, "_m1_standoff_scripted", False))
    STATE.m1_wave = n
    STATE.m1_wave_timer = 0
    count = len(_WAVE_SPAWNS[n]) if STATE.m1_wave_loud else _WAVE_QUIET_COUNT[n]
    for (col, row), kind in list(zip(_WAVE_SPAWNS[n], _WAVE_ROLES[n]))[:count]:
        mx, my = _tc(col, row)
        STATE.enemies.append(spawn_role_enemy(mx, my, kind, n))
        for _ in range(15):
            STATE.particles.append(Particle(mx, my, (150, 150, 150)))
    if n == 2 and not STATE.m1_ciocan_spawned:
        STATE.m1_ciocan_spawned = True
        STATE.enemies.append(spawn_ciocan(*_tc(*_CIOCAN_TILE)))
        STATE.floating_texts.append([
            15 * TILE_SIZE + 32, 25 * TILE_SIZE, "CONTACTS FROM BEHIND!", (255, 70, 40), 120,
        ])
        trigger_radio_chatter(
            'CIOCAN: "{}"'.format(_dialogues.line("m1.radio", "ciocan_entrance", "The clerk's new friend? Let's see.")),
            color=SPEAKER_COLORS.get("CIOCAN", (205, 75, 60)), priority=1,
        )


def _wave_alive(n):
    """Living wave-n enemies, CIOCAN not counted."""
    roles = (role_of(e) for e in STATE.enemies if e.hp > 0)
    return sum(1 for r in roles if r is not None and r.wave == n and r.kind != "ciocan")


def _wave_director():
    w = STATE.m1_wave
    if not 1 <= w < 3:
        return
    STATE.m1_wave_timer += 1
    if _wave_alive(w) > _WAVE_NEXT_ALIVE[w] and STATE.m1_wave_timer < _WAVE_NEXT_FRAMES:
        return
    if w == 2 and not STATE.m1_wave_loud:
        STATE.m1_wave = 3                   # quiet runs skip wave 3
        return
    _spawn_wave(w + 1)


def _fire_spread_update():
    """Bay-door fire grows west and east along row 29 once wave 1 is in."""
    if STATE.m1_wave < 1 or STATE.m1_fire_spread >= 13:
        return
    STATE.m1_fire_timer += 1
    if STATE.m1_fire_timer < _FIRE_SPREAD_FRAMES and STATE.m1_fire_spread:
        return
    STATE.m1_fire_timer = 0
    k = STATE.m1_fire_spread
    STATE.m1_fire_spread += 1
    for col in (13 - k, 17 + k):
        if 1 <= col <= 26:
            x, y = _tc(col, M1_BAY_ROW)
            STATE.fire_zones.append(FireZone(x, y, radius=36, life=36000,
                                             damage=(6, 3), outline=False))


BURN_FRAMES = 150      # an enemy keeps burning 2.5 s after leaving the flames
BURN_DPS = 6.0         # hp per second while alight, before fire_weakness
CORPSE_BURN = 300      # the body of a burning enemy smoulders 5 s


def _tick_burning():
    """Whoever stands in a fire zone catches. Enemies keep burning (and
    taking a little damage) after they step out; Biribel only shows it, his
    burn damage is the molotov's own. A burning enemy's body smoulders."""
    zones = STATE.fire_zones

    def alight(rect):
        return any(math.hypot(rect.centerx - fz.x, rect.centery - fz.y) < fz.radius + 10
                   for fz in zones)

    for e in STATE.enemies:
        if e.hp <= 0:
            continue
        if alight(e.rect):
            e.burn = BURN_FRAMES
        b = getattr(e, "burn", 0)
        if b > 0:
            e.burn = b - 1
            e.hp -= BURN_DPS / 60.0 * e.fire_weakness
    for c in getattr(STATE, "corpses", ()):
        if getattr(c, "burn", 0) > 0:
            c.burn -= 1
    p = STATE.player
    if p is not None and not STATE.player_dead:
        b = getattr(STATE, "_m1_player_burn", 0)
        STATE._m1_player_burn = BURN_FRAMES // 3 if alight(p.rect) else max(0, b - 1)


def _exfil_van_update():
    """First entry into exfil_van (notebook in hand): VASILE's line, then the van
    pulls up at (27,31) and drops 1 rusher + 2 cover, one every 40 frames."""
    p = STATE.player
    if (not STATE.m1_exfil_van_triggered and p is not None and STATE.notebook_collected
            and _in_trigger("exfil_van", p.rect)):
        STATE.m1_exfil_van_triggered = True
        STATE.exfil_van_arrived = True
        STATE.escape_reinforcement_timer = 0
        STATE.escape_reinforcement_count = 0
        trigger_radio_chatter(
            'VASILE: "{}"'.format(_dialogues.line("m1.radio", "exfil_van", "Company on the east road. Move.")),
            priority=1,
        )
        audio.play("door_rattle", volume=0.6)
    if not STATE.exfil_van_arrived or STATE.escape_reinforcement_count >= len(_VAN_DROPS):
        return
    STATE.escape_reinforcement_timer += 1
    if STATE.escape_reinforcement_timer < _VAN_DROP_FRAMES:
        return
    STATE.escape_reinforcement_timer = 0
    (col, row), kind = _VAN_DROPS[STATE.escape_reinforcement_count]
    STATE.escape_reinforcement_count += 1
    mx, my = _tc(col, row)
    STATE.enemies.append(spawn_role_enemy(mx, my, kind, 4))
    audio.play("door_open", volume=0.4)


def _hotwire_smoke_update():
    """25 s after the hotwire panel first opens, the truck smoke burns 4 hp/s.
    Direct hp loss, not take_damage: it must not close the panel."""
    if STATE.m1_hotwire_open_frames <= 0 or STATE.player is None or STATE.player_dead:
        return
    STATE.m1_hotwire_open_frames += 1
    if STATE.m1_hotwire_open_frames < _SMOKE_START_FRAMES:
        return
    if not STATE.m1_smoke_said:
        STATE.m1_smoke_said = True
        trigger_radio_chatter(
            'BIRIBEL: "{}"'.format(_dialogues.line("m1.radio", "hotwire_smoke", "Come on. Come on.")),
            color=C_BIRIBEL, priority=1,
        )
    p = STATE.player
    if math.hypot(p.rect.centerx - STATE.EXFIL_POS[0], p.rect.centery - STATE.EXFIL_POS[1]) > _SMOKE_RADIUS:
        return
    STATE.m1_smoke_tick += 1
    if STATE.m1_smoke_tick >= 60:
        STATE.m1_smoke_tick = 0
        p.hp = max(0, p.hp - _SMOKE_DPS)
        STATE.floating_texts.append([p.rect.centerx, p.rect.centery - 30,
                                     "-{} SMOKE".format(_SMOKE_DPS), (170, 170, 170), 40])


def _hostiles_pending():
    """Waves or van drops still to come: the truck stays shut until they are in."""
    return (1 <= STATE.m1_wave < 3) or (
        STATE.exfil_van_arrived and STATE.escape_reinforcement_count < len(_VAN_DROPS))


def _standoff_beats():
    colors = dict(SPEAKER_COLORS)
    colors.setdefault("BIRIBEL", C_BIRIBEL)
    legacy = [{"speaker": sp, "color": colors.get(sp, (220, 220, 220)), "text": tx}
              for sp, tx in _STANDOFF_LINES]
    return list(_dialogues.beats("m1.standoff", legacy, colors)) or legacy


def _standoff_vo(beat):
    """In-person VO for one beat (VO_211/212/218/213 via the voice manifest); ms, 0 if none."""
    try:
        from audio import voice
        return int(voice.play_line(None, '{}: "{}"'.format(beat["speaker"], beat["text"]),
                                   radio=False) or 0)
    except Exception:
        return 0


def standoff_commander():
    """Commander K (the scripted spotter), or None once he is down."""
    return next((e for e in STATE.enemies if getattr(e, "is_commander", False)), None)


def _update_volkov_escape():
    """Advance Volkov's sprint out through the bay shutter and east off the yard.

    ``to_door`` lifts the shutter just far enough, ducks him under it and slams
    it behind him; ``exterior_run`` takes him east along the row-30 yard to the
    map edge, where he finally clears the fight. Runs from
    ``_standoff_update`` while the standoff owns the frame and from
    ``game_update`` for the loud route (alarm without a standoff).
    """
    if STATE.volkov_escape_timer <= 0:
        return
    STATE.volkov_escape_timer -= 1
    if not STATE.volkov_escape_pos or STATE.volkov_escaped:
        if STATE.volkov_escape_timer == 0:
            STATE.volkov_escaped = True
            STATE.commander_escaped = True
        return
    dt_mul = min(3.0, 60.0 * STATE.dt)
    bay_x = 15 * TILE_SIZE + 32
    bay_wait_y = 28 * TILE_SIZE + 38
    bay_clear_y = 30 * TILE_SIZE + 26
    exit_x = 26 * TILE_SIZE + 48
    exit_y = 30 * TILE_SIZE + 36
    bay_doors = [d for d in STATE.doors if d.is_bay]
    stage = getattr(STATE, "_m1_volkov_escape_stage", "to_door")
    vx, vy = STATE.volkov_escape_pos

    def _sync_bay_collision(d):
        h = max(0, int(TILE_SIZE * (1.0 - d.anim_progress)))
        d.collision_rect = pygame.Rect(d.rect.x, d.rect.y, TILE_SIZE, h) if h > 0 else None

    if stage == "to_door":
        if not getattr(STATE, "_m1_volkov_door_opened", False):
            STATE._m1_volkov_door_opened = True
            audio.play("door_open", volume=0.45)
        for d in bay_doors:
            d.locked = False
            d.target_open = True
            d.manual_timer = 120
            d.anim_progress = min(0.58, d.anim_progress + 0.045 * dt_mul)
            _sync_bay_collision(d)
        dx, dy = bay_x - vx, bay_clear_y - vy
        dist = math.hypot(dx, dy)
        STATE._m1_volkov_angle = math.atan2(dy, dx) if dist > 1.0 else math.pi * 0.5
        waiting_shutter = (vy >= bay_wait_y and bay_doors and bay_doors[0].anim_progress < 0.42)
        if not waiting_shutter and dist > 4.0:
            step = min(dist, _VOLKOV_RUN_DOOR_SPEED * dt_mul)
            vx += (dx / dist) * step
            vy += (dy / dist) * step
            STATE.volkov_escape_pos[0], STATE.volkov_escape_pos[1] = vx, vy
            if STATE.volkov_escape_timer % _VOLKOV_DUST_FRAMES == 0:
                p = Particle(vx, vy + 8, (115, 110, 100))
                p.life = 18
                STATE.particles.append(p)
        if vy >= bay_clear_y or dist <= 4.0:
            STATE._m1_volkov_escape_stage = "exterior_run"
            for d in bay_doors:
                d.target_open = False
                d.locked = True
                d.manual_timer = 0
            audio.play("door_rattle", volume=0.55)
            effects.shake(4)
            if not getattr(STATE, "_m1_volkov_escape_said", False):
                STATE._m1_volkov_escape_said = True
                trigger_radio_chatter(
                    'VASILE: "{}"'.format(_dialogues.line("m1.radio", "volkov_escaped", "Volkov escaped! Get that notebook and get out."))
                )
    else:
        for d in bay_doors:
            d.target_open = False
            d.locked = True
            d.anim_progress = max(0.0, d.anim_progress - 0.075 * dt_mul)
            _sync_bay_collision(d)
        if bay_doors and bay_doors[0].anim_progress <= 0.0 and not getattr(STATE, "_m1_volkov_bay_slammed", False):
            STATE._m1_volkov_bay_slammed = True
            audio.play("door_open", volume=0.4)
        dx, dy = exit_x - vx, exit_y - vy
        dist = math.hypot(dx, dy)
        STATE._m1_volkov_angle = math.atan2(dy, dx) if dist > 1.0 else 0.0
        if dist > 8.0:
            step = min(dist, _VOLKOV_RUN_EXIT_SPEED * dt_mul)
            STATE.volkov_escape_pos[0] = vx + (dx / dist) * step
            STATE.volkov_escape_pos[1] = vy + (dy / dist) * step
            if STATE.volkov_escape_timer % _VOLKOV_DUST_FRAMES == 0:
                p = Particle(vx, vy + 8, (115, 110, 100))
                p.life = 18
                STATE.particles.append(p)
        else:
            STATE.volkov_escaped = True
            STATE.volkov_escape_timer = 0

    if STATE.volkov_escape_timer == 0:
        # Timer ran out mid-yard: close the shutter, still count him gone.
        for d in bay_doors:
            d.anim_progress = 0.0
            d.target_open = False
            d.locked = True
            _sync_bay_collision(d)
        if not getattr(STATE, "_m1_volkov_escape_said", False):
            STATE._m1_volkov_escape_said = True
            trigger_radio_chatter(
                'VASILE: "{}"'.format(_dialogues.line("m1.radio", "volkov_escaped", "Volkov escaped! Get that notebook and get out."))
            )
        STATE.volkov_escaped = True
        STATE.commander_escaped = True


def _standoff_update():
    """Starts when Biribel steps into volkov_standoff with no alarm latched; while
    it plays it owns the frame (True = gameplay frozen).

    ``talk`` speaks the four beats with the shared speech-box pacer, ``spot``
    holds K's red '!' (even if he is dead or stuck behind the row-25 gate),
    ``escape`` latches the alarm and holds the camera on Volkov's sprint out
    through the bay shutter for ``_STANDOFF_ESCAPE_FRAMES`` before control
    returns. The run itself carries on in ``game_update`` afterwards."""
    global _last_keys
    so = getattr(STATE, "_m1_standoff", None)
    p = STATE.player
    if so is None:
        if (getattr(STATE, "_m1_standoff_done", False) or STATE.stealth_failed
                or not STATE.quiet_entry or STATE.volkov_escaped
                or not STATE.volkov_pos or p is None):
            return False
        r = _standoff_rect()
        col, row = p.rect.centerx // TILE_SIZE, p.rect.centery // TILE_SIZE
        if not r or not (r[0] <= col < r[0] + r[2] and r[1] <= row < r[1] + r[3]):
            return False
        from ui import speechbox as _speechbox
        _speechbox.reset_box()
        so = STATE._m1_standoff = {
            "phase": "talk", "t": 0, "next": 0, "idx": -1,
            "spot": 0, "spotter": False, "escape_t": 0, "bar_k": 0.0,
            "beats": _standoff_beats(), "pacer": _speechbox.Pacer(), "shown": 0,
            "scripted_alarm": False, "vpos_0": tuple(STATE.volkov_pos),
        }
    if STATE.stealth_failed and not so.get("scripted_alarm"):
        # Alarm latched some other way mid-play: drop out cleanly; the run is
        # already going and trigger_alarm_early skipped the warning if
        # standoff_3 had spoken it.
        STATE._m1_standoff = None
        STATE._m1_standoff_done = True
        return False
    _last_keys = ()
    STATE.shot_cooldown = max(STATE.shot_cooldown, 2)     # no firing while frozen
    beats = so["beats"]
    px, py = p.rect.centerx, p.rect.centery
    vx, vy = STATE.volkov_pos
    max_cx = max(0, MAP_W * TILE_SIZE - WIDTH)
    max_cy = max(0, MAP_H * TILE_SIZE - HEIGHT)
    phase = so["phase"]

    if phase == "talk":
        so["bar_k"] = min(1.0, so["bar_k"] + 0.1)
        if so["idx"] < len(beats) and so["t"] >= so["next"]:
            so["idx"] += 1
            if so["idx"] < len(beats):
                from ui import speechbox as _speechbox
                b = beats[so["idx"]]
                vo_ms = _standoff_vo(b)
                so["pacer"].start(b["text"], vo_ms=vo_ms, radio=False)
                lead, dur = _speechbox.reveal_window(b["text"], vo_ms, radio=False)
                hold_ms = max(2200, int(lead + dur + 950), vo_ms + 350)
                so["next"] = so["t"] + hold_ms * 60 // 1000
                if so["idx"] == _STANDOFF_SAID_IDX:
                    STATE._m1_standoff_said = True
            else:
                k = standoff_commander()
                if k is not None and k.hp > 0:
                    so["phase"] = "spot"
                    so["spotter"] = True
                    so["spot"] = 0
                    audio.play("menu_hover", volume=0.45)
                else:
                    so["phase"] = "escape"
                    so["escape_t"] = 0
                    so["scripted_alarm"] = True
                    STATE._m1_standoff_scripted = True
                    trigger_alarm_early()
        if 0 <= so["idx"] < len(beats):
            so["shown"] = so["pacer"].step(beats[so["idx"]]["text"])
        so["t"] += 1
        # Volkov backs slightly toward the bay shutter as the exchange sharpens.
        if so["idx"] >= 2:
            v0x, v0y = so["vpos_0"]
            STATE.volkov_pos = (v0x, min(v0y + 16.0, vy + 0.45))
            vx, vy = STATE.volkov_pos
        p.angle = math.atan2(vy - py, vx - px)
        focus_x, focus_y = 0.44 * px + 0.56 * vx, 0.44 * py + 0.56 * vy + 18.0
    elif phase == "spot":
        so["bar_k"] = 1.0
        so["spot"] += 1
        k = standoff_commander()
        if k is not None and k.hp > 0:
            # K can be stranded north of the locked row-25 gate: step him into
            # the gate doorway so the '!' lands on a body the player can see.
            if k.rect.centery < 25 * TILE_SIZE + 16:
                gx, gy = 14 * TILE_SIZE + 32, 25 * TILE_SIZE + 32
                dx, dy = gx - k.rect.centerx, gy - k.rect.centery
                dist = math.hypot(dx, dy)
                if dist > 4.0:
                    k.rect.centerx += int(round((dx / dist) * min(dist, 3.5)))
                    k.rect.centery += int(round((dy / dist) * min(dist, 3.5)))
            k.angle = math.atan2(py - k.rect.centery, px - k.rect.centerx)
            focus_x = (px + vx + k.rect.centerx) / 3.0
            focus_y = (py + vy + k.rect.centery) / 3.0 + 14.0
        else:
            focus_x, focus_y = 0.44 * px + 0.56 * vx, 0.44 * py + 0.56 * vy + 18.0
        p.angle = math.atan2(vy - py, vx - px)
        if so["spot"] >= _STANDOFF_SPOT_FRAMES:
            so["phase"] = "escape"
            so["escape_t"] = 0
            so["scripted_alarm"] = True
            STATE._m1_standoff_scripted = True     # WP7: waves still count this as quiet
            trigger_alarm_early()
    else:
        so["escape_t"] += 1
        _update_volkov_escape()
        for pt in STATE.particles[:]:
            pt.update()
            if pt.life <= 0:
                STATE.particles.remove(pt)
        vp = STATE.volkov_escape_pos or STATE.volkov_pos
        focus_x = 0.38 * px + 0.62 * vp[0]
        focus_y = 0.38 * py + 0.62 * vp[1]
        p.angle = math.atan2(vp[1] - py, vp[0] - px)
        if so["escape_t"] >= _STANDOFF_ESCAPE_FRAMES - 16:
            so["bar_k"] = max(0.0, (_STANDOFF_ESCAPE_FRAMES - so["escape_t"]) / 16.0)
        if so["escape_t"] >= _STANDOFF_ESCAPE_FRAMES or STATE.volkov_escaped:
            STATE._m1_standoff = None
            STATE._m1_standoff_done = True
            return False

    tx = max(0, min(max_cx, focus_x - WIDTH / 2))
    ty = max(0, min(max_cy, focus_y - HEIGHT / 2))
    STATE.camera_x += (tx - STATE.camera_x) * _STANDOFF_CAM_EASE
    STATE.camera_y += (ty - STATE.camera_y) * _STANDOFF_CAM_EASE
    return True


def game_update(keys):
    global _last_keys
    _last_keys = keys
    update_m1_music()   # WP8: optional infiltrate/combat stems; no-op without the files
    # AEGIS Pass E: advance player i-frame timer + sprite blink every frame.
    # Must run BEFORE the death-trigger check below so the timer ticks down
    # even on the frame the player dies (otherwise a freshly-set i-frame
    # window would freeze the blink state on the death frame).
    if STATE.player:
        STATE.player.update_iframes(STATE.dt)
    if STATE.gc_flash_timer > 0:
        STATE.gc_flash_timer -= 1
    # ── Death animation trigger ──
    # Previously this block immediately set request_death_screen=True and
    # returned, which skipped the entire death animation (slow-mo, ragdoll,
    # blood pool, tinnitus, camera tilt). Now we trigger the death animation
    # and let it play out - the death_anim module will set request_death_screen
    # when the 2-second animation completes. We still return early so the rest
    # of the update logic (enemy AI, bullets, etc.) doesn't run on the frame
    # the player dies - subsequent frames will run update_death_anim() via the
    # block at line ~890.
    if STATE.player and STATE.player.hp <= 0 and not STATE.player_dead:
        from entities import death_anim
        death_anim.trigger_death()
        if not STATE.mission_end_time:
            STATE.mission_end_time = _now_ms()
        return tick_camera_fx(MAP_W, MAP_H)
    if STATE.player_dead:
        # B-004: once the death transition has fired nothing else in the sim
        # may run - advance only the death animation (slow-mo, ragdoll,
        # camera collapse, tinnitus) and keep the camera where it fell, so the
        # headless sim stops mutating world state.
        from entities import death_anim
        STATE._death_logic_ticks = death_anim.update_death_anim()
        return tick_camera_fx(MAP_W, MAP_H)
    if STATE.active_read_note or STATE.safe_keypad_active:
        return tick_camera_fx(MAP_W, MAP_H)
    if _standoff_update():
        return tick_camera_fx(MAP_W, MAP_H)
    if getattr(STATE, "_m1_leaf_line_pending", False) and not STATE.request_notebook_inspect:
        # WP6 beat 8: queued once NOTEBOOK_INSPECT has closed (that state blocks
        # the radio and would cut or drop both lines).
        STATE._m1_leaf_line_pending = False
        trigger_radio_chatter(
            'BIRIBEL: "{}"'.format(_dialogues.line("m1.radio", "notebook_leaf", "Half of it's gone. Route twelve.")),
            color=C_BIRIBEL, priority=1,
        )
        trigger_radio_chatter(
            'VASILE: "{}"'.format(_dialogues.line("m1.radio", "files_already", "…Some of this was already in our files."))
        )
    player_hit_this_frame = False
    if STATE.NOTEBOOK_POS is None:
        _init_mission_specials()
    if STATE.player and not STATE.firefight_triggered:
        # Combat only starts from the stealth layer's completed radio call
        # (missions.m1.stealth -> trigger_alarm_early); no position trigger.
        # ── Civilian payoff line (once, on warehouse entry) ──
        if (STATE.player.rect.centery > 21 * TILE_SIZE
                and not STATE.civilian_payoff_done):
            STATE.civilian_payoff_done = True
            _trigger_civilian_payoff()
    if STATE.firefight_triggered:
        if STATE.radio_chatter_stage == 1 and STATE.player.rect.centery > 25 * TILE_SIZE:
            STATE.radio_chatter_stage = 2
            trigger_radio_chatter(
                'VASILE: "{}"'.format(_dialogues.line("m1.radio", "gate_open", "Gate is open. Signatures ahead, watch the corners."))
            )
        if STATE.radio_chatter_stage == 2 and STATE.NOTEBOOK_POS:
            if (
                math.hypot(
                    STATE.player.rect.centerx - STATE.NOTEBOOK_POS[0],
                    STATE.player.rect.centery - STATE.NOTEBOOK_POS[1],
                )
                < 120
            ):
                STATE.radio_chatter_stage = 3
                trigger_radio_chatter(
                    'VASILE: "{}"'.format(_dialogues.line("m1.radio", "safe_locked", "Safe is locked. Look for notes on desks for the code."))
                )
    # ── Staged breach (after notebook acquisition) ──
    if STATE.breach_stage > 0 and STATE.breach_stage < 6:
        STATE.breach_stage_timer += 1
        if STATE.breach_stage == 1:
            if STATE.breach_stage_timer % 40 == 0:
                audio.play("door_rattle", volume=0.2)
                STATE.screen_shake = max(STATE.screen_shake, 2)
            if STATE.breach_stage_timer >= 90:
                STATE.breach_stage = 2
                STATE.breach_stage_timer = 0
        elif STATE.breach_stage == 2:
            if STATE.breach_stage_timer == 1:
                trigger_radio_chatter(
                    'VASILE: "{}"'.format(_dialogues.line("m1.radio", "breach_brace", "BRACE! They're breaching the bay doors!"))
                )
            if STATE.breach_stage_timer >= 90:
                STATE.breach_stage = 3
                STATE.breach_stage_timer = 0
        elif STATE.breach_stage == 3:
            if STATE.breach_stage_timer % 15 == 0:
                audio.play("door_rattle", volume=0.5)
                STATE.screen_shake = max(STATE.screen_shake, 5)
            if STATE.breach_stage_timer >= 120:
                STATE.breach_stage = 4
                STATE.breach_stage_timer = 0
        elif STATE.breach_stage == 4:
            STATE.screen_shake = max(STATE.screen_shake, 4)
            if STATE.breach_stage_timer % 6 == 0 and STATE.player:
                for _ in range(2):
                    px = 15 * TILE_SIZE + _rng_legacy.randint(-3 * TILE_SIZE, 3 * TILE_SIZE)
                    py = 29 * TILE_SIZE + _rng_legacy.randint(-TILE_SIZE, 0)
                    p = Particle(px, py, _rng_legacy.choice([(120, 110, 90), (90, 85, 70)]))
                    p.life = _rng_legacy.randint(30, 60)
                    p.dy = _rng_legacy.uniform(-0.5, 0.5)
                    p.dx = _rng_legacy.uniform(-0.3, 0.3)
                    STATE.particles.append(p)
            if STATE.breach_stage_timer >= 90:
                STATE.breach_stage = 5
                STATE.breach_stage_timer = 0
        elif STATE.breach_stage == 5:
            STATE.gc_flash_timer = 18
            effects.shake(28)
            STATE.mag_spawn_done = True
            STATE.breach_sequence_active = False
            # ═══════════════════════════════════════
            # OPEN BAY DOORS
            # ═══════════════════════════════════════
            for d in STATE.doors:
                if d.is_bay:
                    d.locked = False
                    d.target_open = True
                    d.anim_progress = 1.0
                    d.collision_disabled = True
                    d.manual_timer = 9999
            # ═══════════════════════════════════════
            # OPEN THE GATE (row 15) so rear enemies pour through
            # ═══════════════════════════════════════
            for d in STATE.doors:
                if getattr(d, "is_gate", False):
                    d.locked = False
                    d.target_open = True
                    d.anim_progress = 1.0
                    d.collision_disabled = True
                    d.manual_timer = 9999
            # ═══════════════════════════════════════
            # WAVE 1 FROM THE BAY CORRIDOR (waves 2-3 and CIOCAN follow
            # from _wave_director)
            # ═══════════════════════════════════════
            _spawn_wave(1)
            # ═══════════════════════════════════════
            # EFFECTS
            # ═══════════════════════════════════════
            audio.play("breach", volume=0.9)
            audio.play("explosion", volume=0.7)
            STATE.floating_texts.append([
                15 * TILE_SIZE + 32, 29 * TILE_SIZE,
                "BAY DOOR BREACH!",
                (255, 100, 30), 120,
            ])
            trigger_radio_chatter(
                'VASILE: "{}"'.format(_dialogues.line("m1.radio", "breach_both_sides", "They're coming from both sides! Get to the truck NOW!")),
                color=(220, 80, 60),
                duration=240,
            )
            STATE.breach_stage = 6
    _wave_director()
    _fire_spread_update()
    _exfil_van_update()
    solid_walls = STATE.walls[:]
    sight_walls = list(getattr(STATE, "_m1_sight_walls", STATE.walls))
    for d in STATE.doors:
        if d.collision_rect:
            solid_walls.append(d.collision_rect)
            sight_walls.append(d.collision_rect)
    gate_locked = any(d.locked for d in STATE.doors if getattr(d, "is_gate", False))
    if gate_locked and STATE.player:
        dist_to_console = math.hypot(
            STATE.player.rect.centerx - (13 * TILE_SIZE + 32),
            STATE.player.rect.centery - (25 * TILE_SIZE + 32),
        )
        if dist_to_console < 80:
            if STATE.has_keycard:
                # Keycard bypass - instant open, no minigame
                if keys[pygame.K_e]:
                    for d in STATE.doors:
                        if getattr(d, "is_gate", False):
                            d.locked = False
                            d.target_open = True
                            audio.play("door_open", volume=0.5)
                            STATE.floating_texts.append(
                                [
                                    d.rect.centerx,
                                    d.rect.centery - 20,
                                    "GATE OPENED - KEYCARD",
                                    C_TERMINAL,
                                    120,
                                ]
                            )
                    STATE.gate_hacking = False
                    STATE.gate_hack_progress = 0.0
            else:
                # No keycard - hack minigame
                if keys[pygame.K_e]:
                    STATE.gate_hacking = True
                    STATE.gate_hack_progress += 1.0 / 180.0
                    if (_now_ms() // 200) % 2 == 0:
                        audio.play("menu_hover", volume=0.2)
                    if STATE.gate_hack_progress >= 1.0:
                        for d in STATE.doors:
                            if getattr(d, "is_gate", False):
                                d.locked = False
                                d.target_open = True
                                audio.play("door_open", volume=0.5)
                                STATE.floating_texts.append(
                                    [
                                        d.rect.centerx,
                                        d.rect.centery - 20,
                                        "GATE HACKED",
                                        C_TERMINAL,
                                        120,
                                    ]
                                )
                        STATE.gate_hacking = False
                        STATE.gate_hack_progress = 0.0
                else:
                    STATE.gate_hacking = False
                    STATE.gate_hack_progress = 0.0
        else:
            if STATE.gate_hacking:
                STATE.gate_hacking = False
                STATE.gate_hack_progress = 0.0
    else:
        if STATE.gate_hacking:
            STATE.gate_hacking = False
            STATE.gate_hack_progress = 0.0
    # ── Molotovs: bottle flight + ground fire ──
    # Shared with every other mission via entities.weapons so the throw,
    # the arc, the embers and the damage all read identically everywhere.
    if update_molotovs(solid_walls):
        player_hit_this_frame = True
    _tick_burning()
    if STATE.player and (STATE.mission_phase == "escape" or (
            STATE.mission_phase == "firefight" and STATE.notebook_collected)):
        dist_to_truck = math.hypot(
            STATE.player.rect.centerx - STATE.EXFIL_POS[0],
            STATE.player.rect.centery - STATE.EXFIL_POS[1],
        )
        if dist_to_truck < 80:
            if STATE.enemies or _hostiles_pending():
                # own flag: sharing hotwire_radio_said here ate the hotwire tutorial line
                if keys[pygame.K_e] and not getattr(STATE, "hotwire_not_clear_said", False):
                    STATE.hotwire_not_clear_said = True
                    trigger_radio_chatter(
                        'VASILE: "{}"'.format(_dialogues.line("m1.radio", "exfil_truck_not_clear", "Not yet. Clear the yard before you put your head under that dash.")),
                        valid=lambda: bool(STATE.enemies or _hostiles_pending()),
                        cut_to='VASILE: "{}"'.format(_dialogues.line("m1.radio", "exfil_truck_clear_now", "...No, that was the last of them. Get it started.")))
                STATE.truck_hotwiring = False
                STATE.hotwire_selected_wire = None
            elif not STATE.truck_hotwiring:
                if keys[pygame.K_e]:
                    STATE.truck_hotwiring = True
                    _reset_hotwire_minigame()
                    STATE.m1_hotwire_open_frames = max(1, STATE.m1_hotwire_open_frames)
                    audio.play("door_creak", volume=0.35)
                    if not STATE.hotwire_radio_said:
                        STATE.hotwire_radio_said = True
                        trigger_radio_chatter('VASILE: "{}"'.format(_dialogues.line("m1.radio", "hotwire_tutorial", "Open the panel. Red feeds yellow. Blue wakes green. Black bites white.")))
            else:
                STATE.hotwire_panel_timer = min(60, STATE.hotwire_panel_timer + 1)
                if STATE.hotwire_spark_timer > 0:
                    STATE.hotwire_spark_timer -= 1
        else:
            STATE.truck_hotwiring = False
            STATE.hotwire_stage = 0
            STATE.hotwire_selected_wire = None
            STATE.hotwire_panel_timer = 0
        if STATE.hotwire_fail_flash > 0:
            STATE.hotwire_fail_flash -= 1
        _hotwire_smoke_update()
    if STATE.player:
        if STATE.player.hp <= 0 and not STATE.player_dead:
            # Death animation (Option B - Standard) handles the full sequence:
            # slow-mo, camera collapse, ragdoll, blood pool, tinnitus, radio cut.
            # Replaces the legacy single-burst + shake trigger.
            from entities import death_anim
            death_anim.trigger_death()
        if STATE.player_dead:
            # update_death_anim() advances all 6 layers and returns the
            # number of game-logic ticks to run (slow-mo via accumulator).
            from entities import death_anim
            ticks = death_anim.update_death_anim()
            # During slow-mo we want bullets/enemies to advance at the scaled
            # rate. The caller's existing per-frame logic runs once per tick.
            # We stash the tick count on STATE so the rest of game_update can
            # read it without restructuring the whole function.
            STATE._death_logic_ticks = ticks
        if not STATE.player_dead:
            STATE._death_logic_ticks = 1
        is_moving = False
        if getattr(STATE, "_m1_takedown_lock", 0) > 0:
            STATE._m1_takedown_lock -= 1     # pinned for the takedown
        if not STATE.player_dead:
            dx, dy = 0, 0
            if not STATE.truck_hotwiring and not getattr(STATE, "_m1_takedown_lock", 0):
                # Delta-time aware: speed is in px/frame (e.g. 5), so
                # multiply by (60 * dt) to get px this frame at any FPS.
                # At 60 FPS dt=1/60, so 60*dt = 1 → identical to old behavior.
                _dt_mul = 60.0 * STATE.dt
                if keys[pygame.K_w]:
                    dy -= STATE.player.speed * _dt_mul
                if keys[pygame.K_s]:
                    dy += STATE.player.speed * _dt_mul
                if keys[pygame.K_a]:
                    dx -= STATE.player.speed * _dt_mul
                if keys[pygame.K_d]:
                    dx += STATE.player.speed * _dt_mul
            if dx != 0 and dy != 0:
                dx *= 0.707
                dy *= 0.707
            is_moving = dx != 0 or dy != 0
            STATE.player.move(dx, dy, solid_walls)

    # Unified camera: lerp + first-frame snap + map-bounds clamp + recoil kick + shake.
    # Both missions now use this same code path so the feel of "the camera
    # following the player" cannot drift between them. Aim-direction lookahead
    # shows more of what the player is aiming at; the deadzone kills lerp-tail
    # micro-jitter.
    if STATE.player:
        fcx, fcy = follow_gameplay(
            (STATE.player.rect.centerx, STATE.player.rect.centery),
            MAP_W, MAP_H, aim_angle=STATE.player.angle, who="m1",
        )
    else:
        fcx, fcy = STATE.camera_x, STATE.camera_y
    if STATE.shot_cooldown > 0:
        STATE.shot_cooldown -= 1
    if STATE.is_reloading:
        STATE.reload_timer -= 1
        if STATE.reload_timer <= 0:
            STATE.ammo_in_mag = STATE.mag_size
            STATE.spare_mags -= 1
            STATE.is_reloading = False
    if STATE.player:
        _side_door_breach()
        for d in STATE.doors:
            d.update(STATE.player.rect, STATE.enemies)
    _update_volkov_escape()     # Volkov's run (after Doors so they cannot fight the shutter)
    if STATE.player and not STATE.player_dead:
        # Use raw mouse position for the angle, scaled mouse is for UI
        # but since we are in GAME state, the cursor is hidden and we
        # want the mouse to feel natural.
        # Actually, get_scaled_mouse is correct for the virtual screen coordinates.
        # Aim from the shake-free follow camera (STATE.camera_x/y), matching
        # M2/M3/molotov targeting. Using the render camera (fcx/fcy, which
        # includes recoil kick + shake) made the crosshair world position
        # drift on every shot.
        world_mx, world_my = td.mouse_world(1.2)   # chest height in 2.5D
        STATE.player.angle = math.atan2(
            world_my - STATE.player.rect.centery, world_mx - STATE.player.rect.centerx
        )
    if STATE.melee_active:
        STATE.melee_timer -= 1
        if not STATE.melee_hit_done and STATE.melee_timer <= 10:
            STATE.melee_hit_done = True
            silent = (takedown_target(STATE.player, STATE.enemies, solid_walls)
                      if STATE.player and not STATE.player_dead else None)
            if silent is not None:
                do_takedown(silent)          # WP5: rear arc, unaware -> instant, silent
            elif STATE.player and not STATE.player_dead:
                # Shared melee resolver: range, cone, LOS, damage, particles,
                # shake are all defined in player.resolve_melee.
                nearest = resolve_melee(
                    STATE.player, STATE.enemies, solid_walls, C_BLOOD,
                )
                if nearest:
                    STATE.shots_hit += 1
                    # Per-mission: if you meleed the commander, drop a keycard.
                    # (Commander death is handled in the enemy-death loop below;
                    # melee just damages.)
        if STATE.melee_timer <= 0:
            STATE.melee_active = False
            STATE.melee_hit_done = False  # reset so the next swing can hit
    for b in STATE.bullets[:]:
        b["prev_x"] = b["x"]
        b["prev_y"] = b["y"]
        # Delta-time aware: dx/dy are in px/frame, so multiply by (60*dt).
        _dt_mul = 60.0 * STATE.dt
        b["x"] += b["dx"] * _dt_mul
        b["y"] += b["dy"] * _dt_mul
        b["life"] -= 1
        # ── Entity hits checked BEFORE wall hits ──
        # Previously wall collision ran first (swept clipline check), which
        # meant a bullet that reached the player's hitbox (22px radius) but
        # was also inside a cover rect was absorbed as a "wall hit" and the
        # player took no damage. Now entity hits take priority - if a bullet
        # reaches an entity, it hits that entity, not the cover.
        hit = False
        if b["owner"] == "player":
            current_volkov_pos = None
            if STATE.volkov_pos and not STATE.volkov_escaped:
                current_volkov_pos = (
                    STATE.volkov_escape_pos
                    if (STATE.firefight_triggered and STATE.volkov_escape_pos)
                    else STATE.volkov_pos
                )
            if current_volkov_pos:
                if (
                    math.hypot(
                        b["x"] - current_volkov_pos[0], b["y"] - current_volkov_pos[1]
                    )
                    < 22
                    and not bullet_path_blocked(b, current_volkov_pos[0], current_volkov_pos[1], sight_walls)
                ):
                    hit = True
                    effects.burst(b["x"], b["y"], (200, 180, 100), 6, jitter=2)
                    STATE.floating_texts.append(
                        [b["x"], b["y"] - 20, "NO EFFECT", (200, 150, 50), 30]
                    )
            if not hit and STATE.commander_pos and not STATE.commander_escaped:
                if (
                    math.hypot(b["x"] - STATE.commander_pos[0], b["y"] - STATE.commander_pos[1])
                    < 22
                    and not bullet_path_blocked(b, STATE.commander_pos[0], STATE.commander_pos[1], sight_walls)
                ):
                    hit = True
                    effects.burst(b["x"], b["y"], (200, 180, 100), 6, jitter=2)
                    STATE.floating_texts.append(
                        [b["x"], b["y"] - 20, "NO EFFECT", (200, 150, 50), 30]
                    )
            if not hit:
                for e in STATE.enemies:
                    if (
                        math.hypot(b["x"] - e.rect.centerx, b["y"] - e.rect.centery)
                        < 22
                        and not bullet_path_blocked(b, e.rect.centerx, e.rect.centery, sight_walls)
                    ):
                        e.hp -= b.get("damage", 50)
                        hit = True
                        STATE.shots_hit += 1
                        if STATE.player:
                            e.on_hit(STATE.player.rect.centerx, STATE.player.rect.centery)
                        else:
                            e.alerted = True
                            e.state = "CHASE"
                        # Shared burst (was 12 raw Particle(); now 14 via effects.burst
                        # to match M2's count and richer life/jitter).
                        effects.burst(b["x"], b["y"], C_BLOOD, 14)
                        effects.play_impact(
                            "bullet_impact_enemy", (b["x"], b["y"]), base_volume=0.5,
                        )
                        STATE.blood_decals.append(
                            [b["x"], b["y"], 120, _rng_legacy.randint(8, 16)]
                        )
                        break
        if not hit and b["owner"] == "enemy" and STATE.player and not STATE.player_dead:
            if (
                math.hypot(b["x"] - STATE.player.rect.centerx, b["y"] - STATE.player.rect.centery)
                < 22
                and not bullet_path_blocked(b, STATE.player.rect.centerx, STATE.player.rect.centery, sight_walls)
            ):
                damage = b.get("damage", ENEMY_DAMAGE)
                # AEGIS Pass E: route through take_damage() so i-frames apply.
                # If absorbed by i-frames, still mark the bullet as "hit" so
                # it gets cleaned up, but DO NOT trigger the player-hit feedback
                # (no blood, no shake, no hit-stop) - the player should not
                # receive damage feedback for a hit that did no damage.
                if STATE.player.take_damage(damage):
                    player_hit_this_frame = True
                hit = True
                # Shared max-clamp shake trigger (was direct assignment, which
                # could stomp a larger in-flight shake).
                effects.shake(6)
                effects.burst(b["x"], b["y"], C_BLOOD, 8)
                audio.play("bullet_impact_enemy", volume=0.6)
        # ── Wall hits checked LAST (only if no entity was hit) ──
        # Same fix as mission2.py: entity hits take priority over wall hits
        # so bullets that reach the player aren't absorbed by cover rects.
        if not hit:
            hit = collide_bullet_walls(b, sight_walls)   # rounds pass chain-link
            if hit:
                effects.burst(b["x"], b["y"], (200, 180, 140), 5, jitter=2)
                effects.play_impact("bullet_impact", (b["x"], b["y"]), base_volume=0.4)
        if (
            hit
            or b["life"] <= 0
            or not (-1000 < b["x"] < 3000 and -1000 < b["y"] < 3000)
        ):
            STATE.bullets.remove(b)
    if STATE.player:
        stealth_update(STATE.dt, is_moving, sight_walls, solid_walls)
        update_bricks()
    for e in STATE.enemies[:]:
        if STATE.player and not STATE.player_dead:
            # Breach-wave discipline: keep converging on Biribel during the
            # firefight/escape instead of peeling to SEARCH on stale
            # waypoints. They heard the breach + truck, so they re-fix on
            # the player's position when they've lost sight.
            if getattr(e, "is_breach_enemy", False) and getattr(
                    STATE, "mission_phase", "") in ("firefight", "escape"):
                if getattr(e, "lost_sight_timer", 0) > 30:
                    e.last_seen_pos = (STATE.player.rect.centerx,
                                       STATE.player.rect.centery)
                    e.combat_alert_timer = max(
                        getattr(e, "combat_alert_timer", 0), 240)
                    if getattr(e, "state", "") == "SEARCH":
                        e.state = "CHASE"
                        e.search_timer = 0
            r = role_of(e)
            if r is not None and r.kind == "ciocan":
                handled, charged = ciocan_step(e, solid_walls, sight_walls)
                player_hit_this_frame = player_hit_this_frame or charged
            else:
                handled = role_step(e, STATE.player.rect.centerx, STATE.player.rect.centery,
                                    solid_walls)
            if not handled:
                e.update(
                    STATE.player.rect.centerx,
                    STATE.player.rect.centery,
                    solid_walls,
                    STATE.bullets,
                    STATE.particles,
                    STATE.enemies,
                    STATE.fire_zones,
                    sight_walls=sight_walls,
                    stealth=not STATE.firefight_triggered,
                )
        if e.hp <= 0:
            # Enemy death burst unified with M2 (was 25 raw Particle()).
            effects.burst(e.rect.centerx, e.rect.centery, C_BLOOD, 24)
            STATE.blood_decals.append(
                [e.rect.centerx, e.rect.centery, 160, _rng_legacy.randint(14, 22)]
            )
            # Body topples, bleeds out, and fades instead of vanishing
            # on the death frame (entities/corpse.py).
            body = corpse.spawn_corpse(e)
            if getattr(e, "burn", 0) > 0:
                body.burn = CORPSE_BURN
            if e.is_commander:
                STATE.pickups.append([e.rect.centerx, e.rect.centery, "keycard"])
                STATE.floating_texts.append(
                    [
                        e.rect.centerx,
                        e.rect.centery - 20,
                        "KEYCARD DROPPED",
                        (255, 200, 100),
                        120,
                    ]
                )
                STATE.pickups.append([e.rect.centerx - 20, e.rect.centery + 10, "bandage"])
                STATE.pickups.append([e.rect.centerx + 20, e.rect.centery + 10, "bandage"])
                STATE.floating_texts.append(
                    [
                        e.rect.centerx,
                        e.rect.centery + 20,
                        "BANDAGES DROPPED",
                        (100, 220, 100),
                        120,
                    ]
                )
            elif getattr(e, "is_miniboss", False):
                # CIOCAN: bandage + 2 mags, always.
                STATE.pickups.append([e.rect.centerx, e.rect.centery, "bandage"])
                STATE.pickups.append([e.rect.centerx - 20, e.rect.centery + 10, "mag"])
                STATE.pickups.append([e.rect.centerx + 20, e.rect.centery + 10, "mag"])
                STATE.m1_ciocan_mode = ""
                STATE.floating_texts.append(
                    [e.rect.centerx, e.rect.centery - 20, "CIOCAN DOWN", (255, 200, 100), 120]
                )
            else:
                is_warehouse_enemy = e.rect.centery > 21 * TILE_SIZE
                roll = _rng_legacy.random()
                if is_warehouse_enemy:
                    if roll < 0.30:
                        STATE.pickups.append([e.rect.centerx, e.rect.centery, "bandage"])
                    elif roll < 0.55 and STATE.spare_mags < 3 + walking_sim.warehouse_mag_bonus:
                        STATE.pickups.append([e.rect.centerx, e.rect.centery, "mag"])
                    elif roll < 0.75 and STATE.player_bottles < 4:
                        STATE.pickups.append([e.rect.centerx, e.rect.centery, "bottle"])
                else:
                    if roll < 0.40 and STATE.spare_mags < 3 + walking_sim.warehouse_mag_bonus:
                        STATE.pickups.append([e.rect.centerx, e.rect.centery, "mag"])
                    elif roll < 0.65 and STATE.player_bottles < 4:
                        STATE.pickups.append([e.rect.centerx, e.rect.centery, "bottle"])
            STATE.hostiles_killed += 1
            STATE.enemies.remove(e)
            if STATE.player and not STATE.player_dead:
                audio.play_3d(
                    "bullet_impact_enemy",
                    (e.rect.centerx, e.rect.centery),
                    (STATE.player.rect.centerx, STATE.player.rect.centery),
                    base_volume=0.4,
                )
            else:
                audio.play("bullet_impact_enemy", volume=0.4)
    for p in STATE.particles[:]:
        p.update()
        if p.life <= 0:
            STATE.particles.remove(p)
    corpse.update_corpses()
    for c in STATE.casings[:]:
        c.update(solid_walls)
        if c.life <= 0:
            STATE.casings.remove(c)
    for ft in STATE.floating_texts[:]:
        if len(ft) < 6 or ft[5] != "pin":
            ft[1] -= 1.0
        ft[4] -= 1
        if ft[4] <= 0:
            STATE.floating_texts.remove(ft)
    if STATE.player and not STATE.player_dead:
        for pu in STATE.pickups[:]:
            dx = pu[0] - STATE.player.rect.centerx
            dy = pu[1] - STATE.player.rect.centery
            if math.hypot(dx, dy) < 30:
                if pu[2] == "mag" and STATE.spare_mags < 3 + walking_sim.warehouse_mag_bonus:
                    STATE.spare_mags += 1
                    STATE.floating_texts.append([pu[0], pu[1] - 16, "+1 MAG", C_TERMINAL, 70])
                    audio.play("pickup", volume=0.5)
                    STATE.pickups.remove(pu)
                elif pu[2] == "keycard":
                    STATE.has_keycard = True
                    STATE.floating_texts.append(
                        [pu[0], pu[1] - 16, "GATE KEYCARD ACQUIRED", C_TERMINAL, 120]
                    )
                    audio.play("pickup", volume=0.5)
                    STATE.pickups.remove(pu)
                elif pu[2] == "bandage" and STATE.player.hp < STATE.player.max_hp:
                    # full HP leaves the bandage on the ground for later (M4-M6 idiom)
                    from mobile import scale_campaign_hp as _scale_hp
                    heal_amount = _scale_hp(40)
                    old_hp = STATE.player.hp
                    STATE.player.hp = min(STATE.player.max_hp, STATE.player.hp + heal_amount)
                    actual_healed = STATE.player.hp - old_hp
                    STATE.floating_texts.append(
                        [
                            pu[0],
                            pu[1] - 16,
                            f"+{actual_healed} HP",
                            (100, 220, 100),
                            70,
                        ]
                    )
                    audio.play("pickup", volume=0.5)
                    STATE.pickups.remove(pu)
                elif pu[2] == "bottle" and STATE.player_bottles < 4:
                    STATE.player_bottles += 1
                    STATE.floating_texts.append(
                        [pu[0], pu[1] - 16, "+1 MOLOTOV", (140, 200, 150), 70]
                    )
                    audio.play("pickup", volume=0.5)
                    STATE.pickups.remove(pu)
        if player_hit_this_frame and STATE.truck_hotwiring:
            STATE.truck_hotwiring = False
            STATE.hotwire_stage = 0
            STATE.floating_texts.append(
                [
                    STATE.player.rect.centerx,
                    STATE.player.rect.centery - 40,
                    "INTERRUPTED!",
                    (220, 60, 60),
                    60,
                ]
            )
    return fcx, fcy
