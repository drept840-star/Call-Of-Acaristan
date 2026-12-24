"""Player interactions with the world: doors, safe, NPCs, alarms."""
import math
import pygame
from core.config import (
    TILE_SIZE, audio, C_BIRIBEL, C_VOLKOV,
    DOOR_INTERACT_RANGE, DOOR_MANUAL_OVERRIDE, DOOR_OPEN_RANGE,
)
from core.state import STATE
from fx.effects import shake
from engine.core import now_ms as _now_ms  # RPE6 B-001 timebase
import game.dialogues as _dialogues  # RPE6 P7: radio line text from m1.radio
class Door:
    broken = False      # kicked in (M1 side door): stays open, no E prompt

    def __init__(self, x, y, is_bay=False):
        self.rect = pygame.Rect(x, y, TILE_SIZE, TILE_SIZE)
        self.is_bay = is_bay
        self.anim_progress = 0.0
        self.anim_speed = 0.03 if is_bay else 0.1
        self.target_open = False
        self.manual_timer = 0
        self.collision_rect = pygame.Rect(x, y, TILE_SIZE, TILE_SIZE)
        self.is_gate = False
        self.locked = False
        self.collision_disabled = False
    @property
    def is_open(self):
        return self.anim_progress >= 1.0
    def toggle(self):
        if self.locked or self.broken:
            return
        self.target_open = not self.target_open
        self.manual_timer = DOOR_MANUAL_OVERRIDE
    def break_open(self):
        self.broken = self.target_open = True
        self.anim_progress = 1.0
        self.collision_rect = None
    def update(self, player_rect, enemies=None):
        if self.broken:
            return
        if self.manual_timer > 0:
            self.manual_timer -= 1
        elif not self.is_bay and not self.locked:
            dist = math.hypot(
                player_rect.centerx - self.rect.centerx,
                player_rect.centery - self.rect.centery,
            )
            opened = dist <= DOOR_OPEN_RANGE
            # Chasing guards push through unlocked doors too - otherwise the
            # whole sweep stacks up on a closed panel while the player walks
            # through, which reads as broken AI.
            if not opened and enemies:
                for e in enemies:
                    try:
                        ex, ey = e.rect.centerx, e.rect.centery
                    except Exception:
                        continue
                    if math.hypot(ex - self.rect.centerx,
                                  ey - self.rect.centery) <= DOOR_OPEN_RANGE:
                        opened = True
                        break
            self.target_open = opened
        if self.target_open and self.anim_progress < 1.0:
            self.anim_progress = min(1.0, self.anim_progress + self.anim_speed)
        elif not self.target_open and self.anim_progress > 0.0:
            self.anim_progress = max(0.0, self.anim_progress - self.anim_speed)
        if self.collision_disabled:
            self.collision_rect = None
        else:
            h = max(0, int(TILE_SIZE * (1.0 - self.anim_progress)))
            if h > 0:
                self.collision_rect = pygame.Rect(
                    self.rect.x, self.rect.y, TILE_SIZE, h
                )
            else:
                self.collision_rect = None
def dismiss_note():
    STATE.active_read_note = None
    pygame.mouse.set_visible(False)
def interact_door():
    if not STATE.player or STATE.player_dead:
        return
    closest, closest_dist = None, float("inf")
    for d in STATE.doors:
        if d.broken:
            continue
        dist = math.hypot(
            STATE.player.rect.centerx - d.rect.centerx,
            STATE.player.rect.centery - d.rect.centery,
        )
        if dist <= DOOR_INTERACT_RANGE and dist < closest_dist:
            closest, closest_dist = d, dist
    if closest:
        if closest.locked:
            if closest.is_bay:
                STATE.floating_texts.append([
                    closest.rect.centerx,
                    closest.rect.centery - 20,
                    "BAY DOOR SEALED",
                    (220, 140, 80),
                    70,
                ])
            return
        closest.toggle()
        audio.play(
            "door_open" if closest.is_bay else "door_creak", volume=0.5
        )
        if closest.is_bay:
            for o in STATE.doors:
                if o is not closest and o.is_bay:
                    o.target_open = closest.target_open
                    o.manual_timer = DOOR_MANUAL_OVERRIDE
def handle_interact():
    if not STATE.player or STATE.player_dead:
        return
    if getattr(STATE, "_m1_standoff", None):      # M1 WP6: frozen standoff
        return
    for desk in STATE.desks:
        if math.hypot(
            STATE.player.rect.centerx - desk["x"],
            STATE.player.rect.centery - desk["y"],
        ) < 80:
            STATE.active_read_note = desk["clue"]
            desk["read"] = True
            audio.play("pickup", volume=0.5)
            return
    if not STATE.notebook_collected and STATE.NOTEBOOK_POS:
        dist = math.hypot(
            STATE.player.rect.centerx - STATE.NOTEBOOK_POS[0],
            STATE.player.rect.centery - STATE.NOTEBOOK_POS[1],
        )
        if dist < 96:
            if STATE.breach_stage > 0:
                STATE.floating_texts.append([
                    STATE.NOTEBOOK_POS[0], STATE.NOTEBOOK_POS[1] - 20,
                    "BREACH IN PROGRESS!", (255, 100, 30), 90,
                ])
                return
            # M1 rework WP5: the safe opens unless a guard can see you right now
            # (missions.m1.stealth sets the flag every frame).
            if not getattr(STATE, "_m1_player_seen", False):
                STATE.safe_keypad_active = True
                STATE.safe_keypad_code = ""
                STATE.safe_keypad_target = "742"
                STATE.safe_keypad_callback = _on_safe_opened
                pygame.mouse.set_visible(True)
                audio.play("menu_click", volume=0.5)
            else:
                STATE.floating_texts.append([
                    STATE.NOTEBOOK_POS[0], STATE.NOTEBOOK_POS[1] - 20,
                    "THEY CAN SEE YOU", (220, 60, 60), 90,
                ])
            return
    interact_door()
def _on_safe_opened(success):
    if success:
        STATE.notebook_collected = True
        STATE.floating_texts.append([
            STATE.player.rect.centerx,
            STATE.player.rect.centery - 40,
            "NOTEBOOK ACQUIRED", (50, 200, 100), 120,
        ])
        audio.play("pickup", volume=0.6)
        STATE.request_notebook_inspect = True
        # Lock bay doors - breach will force them open
        for d in STATE.doors:
            if d.is_bay:
                d.locked = True
                d.target_open = False
        # Subtle twist. M1 WP6: Biribel's leaf line (notebook_leaf) then
        # files_already are queued by missions.m1.update once NOTEBOOK_INSPECT
        # closes - that state blocks the radio and cut or dropped them here.
        STATE._m1_leaf_line_pending = True
        # Start staged breach (not instant - builds over ~6 seconds)
        STATE.breach_stage = 1
        STATE.breach_stage_timer = 0
        STATE.mission_phase = "escape"
        STATE.firefight_triggered = True
        # Make sure all enemies are alert
        for e in STATE.enemies:
            e.alerted = True
            e.state = "CHASE"
    else:
        STATE.floating_texts.append([
            STATE.player.rect.centerx,
            STATE.player.rect.centery - 40,
            "WRONG CODE", (220, 60, 60), 90,
        ])
        # Escalating hints: each failed attempt Biribel thinks a little
        # harder out loud, so puzzle fans still solve it themselves but no
        # one is stuck guessing at the safe forever. The 3rd line and every
        # one after it gives the code outright.
        STATE.safe_keypad_wrong_attempts = (
            getattr(STATE, "safe_keypad_wrong_attempts", 0) + 1)
        n = STATE.safe_keypad_wrong_attempts
        if n == 1:
            line = 'VASILE: "{}"'.format(_dialogues.line("m1.radio", "keypad_hint_1", "The memos said something about a shipment number\u2026"))
        elif n == 2:
            line = 'BIRIBEL: "{}"'.format(_dialogues.line("m1.radio", "keypad_hint_2", "Shipment 7742. Only the last three digits."))
        else:
            line = 'BIRIBEL: "{}"'.format(_dialogues.line("m1.radio", "keypad_hint_3", "7\u2026 4\u2026 2. Has to be."))
        trigger_radio_chatter(line, color=C_BIRIBEL, duration=300, priority=1,
                              valid=lambda: STATE.mission_phase != "escape")
# ── Radio director ────────────────────────────────────────────────
# Transmissions enqueue instead of firing instantly. The per-frame pump
# releases the next message only once the previous one has been on air for
# RADIO_MIN_GAP_MS, so two broadcasts can never be born in the same instant
# (which used to stack HUD bubbles AND stack static/chatter/typing sfx into
# mush). priority=1 lines (objective chain, alarms) jump ahead of priority=0
# flavour (Volkov mag throws, PA chatter).
RADIO_MIN_GAP_MS = 2500
RADIO_QUEUE_MAX = 4
# A queued line older than this (radio clock, frozen during blocks) is stale.
RADIO_FLAVOUR_MAX_WAIT_MS = 1500
RADIO_STORY_MAX_WAIT_MS = 6000
# Breath between a cutscene / dialogue ending and the first held line, so a
# transmission never lands on the same frame control comes back.
RADIO_RESUME_BREATH_MS = (600, 900)
# Subtitle sizing. Recorded lines show for the clip + a short tail; text-only
# lines get a reading time of ~55 ms per character (2.2 s floor).
RADIO_TEXT_MS_PER_CHAR = 55
RADIO_TEXT_MIN_MS = 2200
RADIO_SUBTITLE_TAIL_MS = 450
RADIO_CUT_FADE_MS = 120
# A speaker breaking off his own line: the dashed fragment hangs this long
# when he just shuts up; a correction lands this soon after the cut.
RADIO_BREAK_HOLD_MS = 900
RADIO_BREAK_BEAT_MS = 140
# Queue priority of a correction: ahead of every story line.
RADIO_URGENT = 50
_radio_queue = []
_radio_seq = 0
# All radio timing runs on a private clock that only advances while radio is
# allowed. Pause / settings freeze it (VO is paused with them), so a line
# never "finishes" while the game is frozen, and the gap after it is real.
_radio_clock = 0
_radio_last_tick = None
_radio_live_until = 0        # _radio_clock ms; channel busy until then
# The single on-air transmission (or None). ui/radio.py draws from this.
# keys: text, speaker, body, color, start, end, vo_ms, priority
_radio_live = None
_radio_block = None          # current blocker string (None = on air allowed)
_app_state = ""              # FSM state name, fed by app.py each frame
_app_transitioning = False

# FSM states where transmissions may play. Everything else (menus, slot
# select, settings, shop, loading, briefing, every cutscene, notebook,
# pause, death, mission complete) blocks the radio.
RADIO_STATES = ("GAME", "WALK")
# Blocked states that FREEZE the live line instead of cutting it.
RADIO_FREEZE_STATES = ("PAUSED", "SETTINGS")
# In-GAME handoffs: a cutscene has been requested but the FSM has not
# switched yet (the M5 old-faces handoff freezes combat on this flag).
_CUTSCENE_REQUEST_FLAGS = (
    "request_m5_cutscene", "request_escape_cutscene",
    "request_archives_transition_cutscene", "request_broadcast_transition_cutscene",
    "request_chair_break_cutscene", "request_k9_pickup_cutscene",
    "request_ko_transition_cutscene", "request_mission3_fail_cutscene",
    "request_seby_pickup_cutscene", "request_service_transition_cutscene",
    "request_vent_cutscene", "request_volkov_mags_cutscene",
    "request_vostral_pickup_cutscene",
)
# In-GAME conversations / cinematics drawn inside the GAME state.
_DIALOGUE_FLAGS = (
    "walk_dialogue_active", "m4_dialogue_active", "m5_dialogue_active",
    "mission2_evidence_cinematic_active",
    "_m1_standoff",
)


def radio_blocker(state=None):
    """Why the radio may not speak right now (None = it may)."""
    st = _app_state if state is None else state
    if st and st not in RADIO_STATES:
        return "state:" + st
    if _app_transitioning:
        return "transition"
    for flag in _CUTSCENE_REQUEST_FLAGS:
        if getattr(STATE, flag, None):
            return flag
    for flag in _DIALOGUE_FLAGS:
        if getattr(STATE, flag, False):
            return flag
    if getattr(STATE, "mission_phase", "") == "m3_interrogation":
        return "m3_interrogation"
    if (getattr(STATE, "mission2_flank_cutscene_timer", 0) or 0) > 0:
        return "mission2_flank_cutscene"
    if getattr(STATE, "player_dead", False):
        return "player_dead"
    import sys
    ws = sys.modules.get("missions.walking_sim")
    if ws is not None and getattr(ws, "walk_dialogue_active", False):
        return "walk_dialogue_active"
    return None


def _is_freeze(blocker):
    return bool(blocker) and blocker.startswith("state:") and \
        blocker[6:] in RADIO_FREEZE_STATES


def radio_allowed(state=None):
    """True when a transmission may start (or keep playing) right now.

    False during every cutscene (2D engine, the *3d sets, m5mid3d, m5martial,
    route12, m3, m4aftermath, oil_rig_3d all run in the CUTSCENE /
    ESCAPE_CUTSCENE states), a pending cutscene handoff, dialogue boxes /
    interrogation, death / fail / complete screens and every menu."""
    return radio_blocker(state) is None


def _split_radio(text):
    try:
        from audio.voice import _split_speaker
        sp, body = _split_speaker(text or "")
    except Exception:
        sp, body = "", text or ""
    return sp, body.strip().strip('"').strip()


def subtitle_ms(text, vo_ms=0):
    """How long a transmission stays on screen."""
    if vo_ms:
        return int(vo_ms) + RADIO_SUBTITLE_TAIL_MS
    _sp, body = _split_radio(text)
    return max(RADIO_TEXT_MIN_MS, RADIO_TEXT_MS_PER_CHAR * len(body))


def _remove_radio_pins():
    STATE.floating_texts[:] = [
        ft for ft in STATE.floating_texts
        if not (len(ft) >= 6 and ft[5] == "pin")]


def _cut_live_line(squelch=True):
    """Kill the on-air line: ~120 ms VO fade, squelch tail, UI gone."""
    global _radio_live, _radio_live_until
    live = _radio_live
    _radio_live = None
    _radio_live_until = _radio_clock
    _remove_radio_pins()
    if live is None:
        return
    if live.get("vo_ms"):
        try:
            from audio import voice
            voice.fade_out(RADIO_CUT_FADE_MS)
        except Exception:
            pass
    try:
        audio.scheduled[:] = [s for s in audio.scheduled
                              if s.get("name") != "type_tick"]
        audio.stop("radio_chatter")
    except Exception:
        pass
    if squelch:
        try:
            audio.play("squelch_tail", volume=0.3)
        except Exception:
            pass


def _revealed_chars(live):
    """How much of the live body the widget has typed out (ui.radio pacing)."""
    try:
        from ui.radio import TYPE_MS_PER_CHAR
    except Exception:
        TYPE_MS_PER_CHAR = 30
    body = live.get("body") or ""
    vo = live.get("vo_ms") or 0
    type_ms = vo * 0.92 if vo else max(1, len(body)) * TYPE_MS_PER_CHAR
    age = _radio_clock - live["start"]
    return len(body) if type_ms <= 0 else int(len(body) * min(1.0, age / type_ms))


def _break_off(follow_up=False):
    """The speaker cuts HIMSELF off: VO dies mid-word, the subtitle freezes
    on what he got out with a dash, and it hangs a beat so the player sees
    him stop. With ``follow_up`` the next line comes in right on top of it.
    Returns False when nothing was on air (or he had barely keyed up, in
    which case the line is just dropped)."""
    global _radio_live, _radio_live_until
    live = _radio_live
    if live is None:
        return False
    if live.get("vo_ms"):
        try:
            from audio import voice
            voice.interrupt()
        except Exception:
            pass
    try:
        audio.scheduled[:] = [s for s in audio.scheduled
                              if s.get("name") != "type_tick"]
        audio.stop("radio_chatter")
    except Exception:
        pass
    body = live.get("body") or ""
    n = _revealed_chars(live)
    if n >= len(body):
        # He already finished the sentence: nothing to break off, just end it.
        _cut_live_line(squelch=not follow_up)
        return True
    said = body[:n].rstrip(" ,.;:!?…-")
    if len(said) < 3:
        _cut_live_line(squelch=not follow_up)
        return True
    live = dict(live, body=said + "-", orig_body=body,
                cut_frac=n / float(max(1, len(body))), cut=True, valid=None, cut_to=None,
                vo_ms=0, end=_radio_clock + RADIO_BREAK_HOLD_MS)
    _radio_live = live
    _radio_live_until = _radio_clock + (RADIO_BREAK_BEAT_MS if follow_up
                                        else RADIO_BREAK_HOLD_MS + 400)
    if not follow_up:
        try:
            audio.play("squelch_tail", volume=0.3)
        except Exception:
            pass
    return True


def radio_interrupt(speaker=None, text=None, color=(100, 160, 220), valid=None,
                    cut_to=None):
    """A character stops talking because the game no longer matches his line.

    ``speaker`` limits it to that character (None = whoever is on air).
    ``text`` is what he says instead ("Forget it - he's here!"); it jumps the
    queue and lands right on top of the broken-off line. Without ``text`` he
    just shuts up. His stale queued lines are dropped either way.
    Returns True when a live line was cut."""
    global _radio_seq
    sp = (speaker or "").upper()
    live = _radio_live
    mine = live is not None and (not sp or (live.get("speaker") or "").upper() == sp)
    if sp:
        _radio_queue[:] = [e for e in _radio_queue
                           if (_split_radio(e[2])[0] or "").upper() != sp]
    cut = _break_off(follow_up=bool(text)) if mine else False
    if text:
        _radio_seq += 1
        _radio_queue.append((RADIO_URGENT, _radio_seq, text, color, 320,
                             _radio_clock, valid, cut_to))
        pump_radio()
    return cut


def _premise_gone(live):
    """The live line stopped matching the game: the speaker breaks off, and
    says his ``cut_to`` correction if the line carries one."""
    follow = live.get("cut_to")
    if callable(follow):
        try:
            follow = follow()
        except Exception:
            follow = None
    if follow:
        radio_interrupt(live.get("speaker"), follow, color=live.get("color"))
    else:
        _break_off()


def _drop_flavour():
    _radio_queue[:] = [e for e in _radio_queue if e[0] > 0]


def radio_cutscene_cut():
    """Every cutscene entry calls this (app.start_cutscene, and the pump's
    blocked edge as a safety net): cut the live line, hold critical lines,
    drop flavour."""
    _cut_live_line()
    _drop_flavour()


def clear_radio():
    """Drop queued transmissions (mission start / restart / death)."""
    global _radio_live_until, _radio_live
    _radio_queue.clear()
    # A quit mid-standoff must not leave the M1 WP6 radio block standing.
    STATE._m1_standoff = None
    _radio_live = None
    _radio_live_until = _radio_clock
    _remove_radio_pins()


def queue_depth():
    return len(_radio_queue)


def live_line():
    """The transmission currently on air (dict) or None."""
    return _radio_live


def radio_clock():
    return _radio_clock


def _radio_release(text, color, duration, priority=0, valid=None, cut_to=None):
    """Put one transmission on air. Returns the voice clip length in ms
    (0 if the line has no recording yet)."""
    global _radio_live
    # Recorded line? Play it through the radio filter. Otherwise fall back
    # to the procedural static + mumble so unvoiced lines still sound like
    # radio. When a voice plays, the static drops way down: the radio filter
    # already adds its own squelch, and a 0.4 static burst on top of it
    # buried the actor.
    vo_ms = 0
    try:
        from audio import voice
        vo_ms = voice.play_line(None, text, radio=True)
    except Exception as exc:
        print(f"[voice] radio VO skipped: {exc}")
    if vo_ms:
        try:
            from audio.voice import RADIO_STATIC_UNDER_VO
        except Exception:
            RADIO_STATIC_UNDER_VO = 0.12
        audio.play("radio_static", volume=RADIO_STATIC_UNDER_VO)
    else:
        audio.play("radio_static", volume=0.4)
        audio.play("radio_chatter", volume=0.3)
    # The widget types the line out, so fake the terminal typing audio
    # with scheduled ticks. Limit count so long radio lines do not become noisy.
    tick_i = 0
    for ch in text:
        if ch and not ch.isspace():
            if tick_i < 34 and (tick_i % 2 == 0 or ch in ".!?"):
                audio.schedule(8 + tick_i * 2, "type_tick", volume=0.085)
            tick_i += 1
    show_ms = subtitle_ms(text, vo_ms)
    speaker, body = _split_radio(text)
    _radio_live = {
        "text": text, "speaker": speaker, "body": body, "color": color,
        "start": _radio_clock, "end": _radio_clock + show_ms,
        "vo_ms": vo_ms, "priority": priority, "valid": valid, "cut_to": cut_to,
    }
    # No floating-text "pin" any more (T6): ui.radio.RadioTransmission reads
    # live_line() and runs on the radio clock, so the on-screen time is
    # subtitle_ms() and the caller's legacy frame duration is ignored (it
    # was why long recorded lines vanished mid-sentence).
    return vo_ms


def trigger_radio_chatter(text, color=(100, 160, 220), duration=360, priority=0,
                          valid=None, cut_to=None, interrupt=False):
    """Enqueue a transmission. Back-compatible: priority is optional.

    ``interrupt=True``: the line answers something that just happened, so
    whoever is on air breaks off and this lands on top of him.

    ``valid`` is the line's premise (a callable). If it turns False while the
    line is on air the speaker breaks off mid-word; ``cut_to`` is what he
    says instead (text, or a callable returning text / None). A queued line
    whose premise is gone is never said.

    While the radio is blocked (cutscene, dialogue, menus...) priority 0
    flavour is dropped on the floor and priority > 0 lines are held until
    the block lifts."""
    global _radio_seq
    if interrupt and _radio_live is not None and radio_blocker() is None:
        radio_interrupt(None, text, color=color, valid=valid, cut_to=cut_to)
        return
    if priority <= 0:
        blocker = radio_blocker()
        # Fades and pause only hold; cutscenes / dialogue / menus drop flavour.
        if blocker and blocker != "transition" and not _is_freeze(blocker):
            return
    if len(_radio_queue) >= RADIO_QUEUE_MAX:
        for i, entry in enumerate(_radio_queue):
            if entry[0] == 0:          # drop oldest droppable flavour line
                del _radio_queue[i]
                break
        else:                          # queue is all critical: drop oldest
            del _radio_queue[0]
    _radio_seq += 1
    speaker, _body = _split_radio(text)
    if priority <= 0 and speaker:
        # A new flavour line supersedes the speaker's stale queue and cuts his
        # live line, so he never talks over himself.
        _radio_queue[:] = [e for e in _radio_queue
                           if _split_radio(e[2])[0] != speaker]
        if _radio_live and _radio_live.get("speaker") == speaker:
            # He changes his mind mid-sentence, and the new line comes
            # straight in on top of the broken one.
            _break_off(follow_up=True)
    _radio_queue.append((priority, _radio_seq, text, color, duration, _radio_clock,
                         valid, cut_to))
    pump_radio()


def clear_radio_queue():
    """Drop every queued transmission and silence the live one.

    Used when a cutscene takes over: queued barks from the previous beat
    must not type over cutscene captions (KO handoff on the checkpoint
    path hit exactly this).
    """
    _radio_queue.clear()
    _cut_live_line()


def pump_radio(state=None, transitioning=False):
    """Advance the radio clock and release at most one queued transmission.

    Call once per frame with the FSM state name (app.py does). Tests may
    call it bare: the last state given sticks."""
    global _radio_clock, _radio_last_tick, _radio_live_until, _radio_live
    global _radio_block, _app_state, _app_transitioning
    if state is not None:
        _app_state = state
        _app_transitioning = bool(transitioning)
    now = _now_ms()
    dt = 0 if _radio_last_tick is None else max(0, min(250, now - _radio_last_tick))
    _radio_last_tick = now
    blocker = radio_blocker()
    if blocker is not None:
        # Entering a hard block (from on-air or from a freeze, e.g. pause ->
        # quit to menu) cuts the live line; a freeze just stops the clock.
        if not _is_freeze(blocker) and (_radio_block is None
                                        or _is_freeze(_radio_block)
                                        or _radio_block == "transition"):
            _cut_live_line()
            if blocker != "transition":
                _drop_flavour()
        _radio_block = blocker
        return
    if _radio_block is not None:
        was_freeze = _is_freeze(_radio_block)
        _radio_block = None
        if not was_freeze:
            lo, hi = RADIO_RESUME_BREATH_MS
            breath = lo + (_radio_seq * 97) % (hi - lo + 1)
            _radio_live_until = max(_radio_live_until, _radio_clock + breath)
    _radio_clock += dt
    if _radio_live is not None and _radio_clock >= _radio_live["end"]:
        _radio_live = None
    # A line whose premise is gone (e.g. "Maru is inside" while he is in the
    # room) cuts itself off on air, and is dropped from the queue.
    if _radio_live is not None and _radio_live.get("valid") \
            and not _radio_live["valid"]():
        _premise_gone(_radio_live)
    _radio_queue[:] = [e for e in _radio_queue
                       if _radio_clock - e[5] <= (RADIO_STORY_MAX_WAIT_MS if e[0] > 0
                                                  else RADIO_FLAVOUR_MAX_WAIT_MS)
                       and (e[6] is None or e[6]())]
    if _radio_clock < _radio_live_until or not _radio_queue:
        return
    _radio_queue.sort(key=lambda e: (-e[0], e[1]))
    pri, _seq, text, color, duration, _queued_at, valid, cut_to = _radio_queue.pop(0)
    vo_ms = _radio_release(text, color, duration, pri, valid, cut_to) or 0
    # Hold the channel for the entire subtitle, not just the VO/minimum gap.
    # Unvoiced lines used to be replaced while the widget was still typing.
    readable_until = _radio_live["end"] if _radio_live else _radio_clock
    _radio_live_until = max(_radio_clock + RADIO_MIN_GAP_MS,
                            _radio_clock + vo_ms + 350, readable_until + 650)


def trigger_alarm_early():
    if STATE.stealth_failed:
        return
    STATE.stealth_failed = True
    STATE.firefight_triggered = True
    # An alarm after the safe opened must not undo "escape": the truck
    # hotwire and MISSION_COMPLETE only run in that phase.
    if STATE.mission_phase != "escape":
        STATE.mission_phase = "firefight"
    STATE.quiet_entry = False
    # Cancel any active sighting
    if STATE.volkov_sighting_timer > 0:
        STATE.volkov_sighting_timer = 0
    # Start Volkov escape if he hasn't left yet
    if not STATE.volkov_escaped and STATE.volkov_pos:
        STATE.volkov_escape_pos = list(STATE.volkov_pos)
        # Long enough for the sprint out through the bay shutter and east off
        # the yard (m1.update._update_volkov_escape owns the path).
        STATE.volkov_escape_timer = 210
        STATE._m1_volkov_escape_stage = "to_door"
        STATE._m1_volkov_door_opened = False
        STATE._m1_volkov_bay_slammed = False
        STATE._m1_volkov_escape_said = False
        STATE._m1_volkov_angle = math.pi * 0.5
        # M1 WP6: the quiet-route standoff already spoke this line in person.
        if not getattr(STATE, "_m1_standoff_said", False):
            trigger_radio_chatter(
                'VOLKOV: "{}"'.format(_dialogues.line("m1.radio", "alarm_volkov", "Read it before you hand it over!")),
                color=C_VOLKOV, priority=1,
            )
    STATE.volkov_escaped = False
    STATE.commander_escaped = False
    shake(12)
    audio.play("alarm", volume=0.5, loops=0)
    for e in STATE.enemies:
        e.alerted = True
        e.state = "CHASE"
    STATE.floating_texts.append([
        STATE.player.rect.centerx,
        STATE.player.rect.centery - 40,
        "ALARM TRIGGERED!", (220, 60, 60), 120,
    ])
    STATE.radio_chatter_stage = 1
    trigger_radio_chatter(
        'VASILE: "{}"'.format(_dialogues.line("m1.radio", "alarm_vasile", "Biribel, they spotted you! Alarm is active!"))
    )
