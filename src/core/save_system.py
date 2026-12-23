"""3-slot JSON save system for campaign progress.

Files live at the project root (not the CWD) and are written atomically via
``core.json_store`` - a crash mid-write can never corrupt the only copy.
"""
import os
import time
from pathlib import Path

from core import json_store

# ACA_SAVE_SUFFIX lets two game processes run side-by-side (e.g. the
# tools/mp_arena_duo.py host + join pair) without overwriting each
# other's progress: ACA_SAVE_SUFFIX=_p1 -> save_data_p1.json.
_SAVE_SUFFIX = os.environ.get("ACA_SAVE_SUFFIX", "")
_BASE_DIR = Path(__file__).resolve().parents[2]
try:
    from mobile import data_dir as _mobile_data_dir
    _BASE_DIR = _mobile_data_dir(_BASE_DIR)
except Exception:
    pass
SAVE_FILE = str(_BASE_DIR / ("save_data%s.json" % _SAVE_SUFFIX))
SLOT_COUNT = 3
_current_slot = 0

# active_mission key → (slot mission id, dossier label, flags written on completion)
_MISSION_RECORDS = {
    "MISSION1": (
        "MISSION_1",
        "Mission 1 - Black Notebook",
        {"mission1_complete": True},
    ),
    "MISSION2": (
        "MISSION_2",
        "Mission 2 - Quiet on Route 12",
        {"mission1_complete": True, "mission2_complete": True},
    ),
    "MISSION3": (
        "MISSION_3",
        "Mission 3 - The Vostral",
        {"mission1_complete": True, "mission2_complete": True,
         "mission3_complete": True},
    ),
    "MISSION4": (
        "MISSION_4",
        "Mission 4 - The Aftermath",
        {"mission1_complete": True, "mission2_complete": True,
         "mission3_complete": True, "mission4_complete": True},
    ),
    "MISSION5": (
        "MISSION_5",
        "Mission 5 - Martial Law",
        {"mission1_complete": True, "mission2_complete": True,
         "mission3_complete": True, "mission4_complete": True,
         "mission5_complete": True},
    ),
    "MISSION6": (
        "MISSION_6",
        "Mission 6 - Whiteout",
        {"mission1_complete": True, "mission2_complete": True,
         "mission3_complete": True, "mission4_complete": True,
         "mission5_complete": True, "mission6_complete": True},
    ),
    "MISSION7": (
        "MISSION_7",
        "Mission 7 - Fallow Ground",
        {"mission1_complete": True, "mission2_complete": True,
         "mission3_complete": True, "mission4_complete": True,
         "mission5_complete": True, "mission6_complete": True,
         "mission7_complete": True},
    ),
    "MISSION8": (
        "MISSION_8",
        "Mission 8 - The Call",
        {"mission1_complete": True, "mission2_complete": True,
         "mission3_complete": True, "mission4_complete": True,
         "mission5_complete": True, "mission6_complete": True,
         "mission7_complete": True, "mission8_complete": True},
    ),
}


def _empty_slot(slot_index):
    return {
        "slot": slot_index,
        "occupied": False,
        "last_completed_mission": "",
        "last_completed_label": "No missions completed",
        "total_time": "00:00",
        "updated_at": 0,
        "progress": "",
        "checkpoint": "",
        "stats": {},
        "flags": {},
    }


def _default_data():
    return {
        "version": 1,
        "current_slot": 0,
        "completed_missions": [],
        "slots": [_empty_slot(i) for i in range(SLOT_COUNT)],
    }


_LOAD_CACHE = {"key": None, "data": None, "path": None, "checked_at": 0.0}
_STAT_TTL_S = 0.5


def _save_stat_key(path):
    try:
        st = os.stat(path)
        return (path, st.st_mtime_ns, st.st_size)
    except OSError:
        return (path, -1, -1)


def _clone_data(d):
    return {
        "version": d.get("version", 1),
        "current_slot": d.get("current_slot", 0),
        "completed_missions": list(d.get("completed_missions") or []),
        "slots": [
            {
                **s,
                "stats": dict(s.get("stats") or {}),
                "flags": dict(s.get("flags") or {}),
            }
            for s in d.get("slots", [])
        ],
    }


def load_data():
    now_m = time.monotonic()
    if (
        _LOAD_CACHE["data"] is not None
        and _LOAD_CACHE["path"] == SAVE_FILE
        and (now_m - _LOAD_CACHE["checked_at"]) < _STAT_TTL_S
    ):
        return _clone_data(_LOAD_CACHE["data"])
    key = _save_stat_key(SAVE_FILE)
    if _LOAD_CACHE["key"] == key and _LOAD_CACHE["data"] is not None:
        _LOAD_CACHE["path"] = SAVE_FILE
        _LOAD_CACHE["checked_at"] = now_m
        return _clone_data(_LOAD_CACHE["data"])
    data = json_store.load_with_backup(SAVE_FILE, _default_data)
    if not isinstance(data, dict):
        data = _default_data()
    slots = data.get("slots", [])
    fixed = _default_data()
    try:
        fixed["current_slot"] = max(
            0, min(SLOT_COUNT - 1, int(data.get("current_slot", 0)))
        )
    except (TypeError, ValueError):
        pass
    for i in range(SLOT_COUNT):
        if i < len(slots) and isinstance(slots[i], dict):
            merged = _empty_slot(i)
            merged.update(slots[i])
            merged["slot"] = i
            fixed["slots"][i] = merged
    raw_done = data.get("completed_missions")
    if isinstance(raw_done, (list, tuple, set)):
        fixed["completed_missions"] = sorted({
            str(m).strip().upper() for m in raw_done if str(m).strip()
        })
    _LOAD_CACHE["key"] = _save_stat_key(SAVE_FILE)
    _LOAD_CACHE["data"] = _clone_data(fixed)
    _LOAD_CACHE["path"] = SAVE_FILE
    _LOAD_CACHE["checked_at"] = now_m
    return fixed


_save_locked = False


def is_save_locked():
    """True while in a Settings chapter-jump sandbox (all disk saves blocked)."""
    return bool(_save_locked)


def set_save_locked(locked):
    """Enable or disable disk save protection (used by Settings Jump tab)."""
    global _save_locked
    _save_locked = bool(locked)


def save_data(data):
    if _save_locked:
        return False
    _LOAD_CACHE["key"] = None
    _LOAD_CACHE["data"] = None
    _LOAD_CACHE["path"] = None
    _LOAD_CACHE["checked_at"] = 0.0
    try:
        json_store.atomic_write(SAVE_FILE, data)
        return True
    except Exception as e:
        print(f"Save failed: {e}")
        return False


def select_slot(slot_index):
    global _current_slot
    idx = max(0, min(SLOT_COUNT - 1, int(slot_index)))
    _current_slot = idx
    data = load_data()
    if data.get("current_slot") != idx:
        data["current_slot"] = idx
        save_data(data)


def current_slot_index():
    return _current_slot


def get_slot(slot_index=None):
    idx = _current_slot if slot_index is None else max(0, min(SLOT_COUNT - 1, int(slot_index)))
    return load_data()["slots"][idx]


def start_new_campaign(slot_index=None):
    global _current_slot
    if _save_locked:
        return
    idx = _current_slot if slot_index is None else max(0, min(SLOT_COUNT - 1, int(slot_index)))
    _current_slot = idx
    data = load_data()
    slot = _empty_slot(idx)
    slot.update({
        "occupied": True,
        "last_completed_mission": "",
        "last_completed_label": "Campaign started - Mission 1 in progress",
        "updated_at": int(time.time()),
        "progress": "walk",
        "checkpoint": "",
        "stats": {},
        "flags": {"mission1_started": True},
    })
    data["slots"][idx] = slot
    data["current_slot"] = idx
    save_data(data)
    try:
        from core.state import STATE as _st_new  # lazy: keep save_system independent at import
        _st_new.campaign_choices.clear()
    except Exception:
        pass


def set_slot_progress(progress, slot_index=None, checkpoint=None):
    """Record campaign progress and, optionally, its deepest checkpoint.

    No-op when the target slot is empty so headless/dev code paths can call
    mission-start functions without creating phantom saves.

    ``checkpoint`` is deliberately a small mission-owned token rather than a
    copy of runtime state.  It lets a fresh process resume a later mission at
    its deepest reached phase without serializing pygame objects or mutable
    combat state.
    """
    if _save_locked:
        return
    idx = _current_slot if slot_index is None else max(0, min(SLOT_COUNT - 1, int(slot_index)))
    data = load_data()
    slot = data["slots"][idx]
    if not slot.get("occupied"):
        return
    same_progress = slot.get("progress") == progress
    if same_progress and checkpoint is None:
        return
    slot["progress"] = progress
    if checkpoint is not None:
        slot["checkpoint"] = str(checkpoint)
    elif not same_progress:
        slot["checkpoint"] = ""
    save_data(data)


_M3_CHECKPOINT_NAMES = {
    "breakout": "Breakout", "comms": "Comms Wing", "archives": "Archives",
    "kill_order": "Kill Order", "broadcast": "Broadcast Wing",
}


def m3_checkpoint_label(slot):
    """'Mission 3 - Kill Order' for a mid-M3 save, else None."""
    if slot.get("last_completed_mission") != "MISSION_2" or slot.get("progress") != "m3":
        return None
    name = _M3_CHECKPOINT_NAMES.get(slot.get("checkpoint", ""))
    return "Mission 3 - " + name if name else None


def get_slot_flags(slot_index=None):
    """Copy of the slot's flags dict (empty for an empty slot)."""
    return dict(get_slot(slot_index).get("flags") or {})


def set_slot_flags(flags, slot_index=None):
    """Merge ``flags`` into an occupied slot (no-op on an empty one, like
    ``set_slot_progress``).  Used for story choices that later missions read,
    such as ``m8_route`` from the Mission 7 radio."""
    if _save_locked:
        return
    idx = _current_slot if slot_index is None else max(0, min(SLOT_COUNT - 1, int(slot_index)))
    data = load_data()
    slot = data["slots"][idx]
    if not slot.get("occupied"):
        return
    merged = dict(slot.get("flags") or {})
    merged.update(flags or {})
    slot["flags"] = merged
    save_data(data)


def record_campaign_choice(key, value, slot_index=None):
    """Record a player choice both in-session (STATE.campaign_choices) and in the active save slot."""
    try:
        from core.state import STATE as _st_ch  # lazy: avoid import cycle with core.state
        choices = getattr(_st_ch, "campaign_choices", None)
        if not isinstance(choices, dict):
            choices = {}
            _st_ch.campaign_choices = choices
        choices[str(key)] = value
    except Exception:
        pass
    set_slot_flags({str(key): value}, slot_index=slot_index)


def get_campaign_choices(slot_index=None):
    """Merged campaign choice flags: active save slot flags overlaid with live in-session choices."""
    merged = {}
    try:
        merged.update(get_slot_flags(slot_index) or {})
    except Exception:
        pass
    try:
        from core.state import STATE as _st_ch  # lazy: avoid import cycle with core.state
        session_choices = getattr(_st_ch, "campaign_choices", None)
        if isinstance(session_choices, dict):
            merged.update(session_choices)
    except Exception:
        pass
    return merged


def mission_complete_record(active_mission, total_time, stats=None):
    """Map an active_mission key to slot fields. Returns None if unknown."""
    rec = _MISSION_RECORDS.get(active_mission)
    if rec is None:
        print(f"save_system: unknown mission {active_mission!r} - not saving")
        return None
    mission_id, label, flags = rec
    return {
        "mission_id": mission_id,
        "label": label,
        "total_time": total_time,
        "stats": stats or {},
        "flags": dict(flags),
    }


_MISSION_ID_TO_INDEX = {
    "MISSION_1": 1, "MISSION_2": 2, "MISSION_3": 3, "MISSION_4": 4,
    "MISSION_5": 5, "MISSION_6": 6, "MISSION_7": 7, "MISSION_8": 8,
}


def get_unlocked_missions(data=None):
    """Return canonical completed mission keys across global history and all slots.

    Keys: ``MISSION1``..``MISSION8``, plus route-specific ``MISSION8_REVENGE``
    and ``MISSION8_DUTY``. Unlocks survive starting a new campaign in a slot
    and also recognize pre-existing legacy slot saves automatically.
    """
    src = load_data() if data is None else data
    unlocked = set()
    for item in (src.get("completed_missions") or ()):
        tok = str(item).strip().upper()
        if tok:
            unlocked.add(tok)
    for slot in (src.get("slots") or ()):
        if not isinstance(slot, dict) or not slot.get("occupied"):
            continue
        last_idx = _MISSION_ID_TO_INDEX.get(str(slot.get("last_completed_mission") or ""), 0)
        for n in range(1, last_idx + 1):
            unlocked.add(f"MISSION{n}")
        flags = slot.get("flags") or {}
        for n in range(1, 9):
            if flags.get(f"mission{n}_complete"):
                unlocked.add(f"MISSION{n}")
        slot_has_m8 = (
            last_idx >= 8
            or bool(flags.get("mission8_complete"))
            or bool(flags.get("mission8_revenge_complete"))
            or bool(flags.get("mission8_duty_complete"))
        )
        if flags.get("mission8_revenge_complete"):
            unlocked.add("MISSION8")
            unlocked.add("MISSION8_REVENGE")
        if flags.get("mission8_duty_complete"):
            unlocked.add("MISSION8")
            unlocked.add("MISSION8_DUTY")
        if (slot_has_m8
                and not flags.get("mission8_revenge_complete")
                and not flags.get("mission8_duty_complete")):
            route = str(flags.get("m8_route") or "").strip().lower()
            if route == "duty":
                unlocked.add("MISSION8_DUTY")
            elif route == "revenge":
                unlocked.add("MISSION8_REVENGE")
            else:
                # Legacy M8 completion saved without m8_route: unlock both routes.
                unlocked.add("MISSION8_REVENGE")
                unlocked.add("MISSION8_DUTY")
    return unlocked


def is_mission_unlocked(mission_key):
    """Return True if ``mission_key`` (e.g. 'MISSION3', 'MISSION8_DUTY') is completed."""
    return str(mission_key).strip().upper() in get_unlocked_missions()


def save_mission_complete_record(active_mission, total_time, stats=None, slot_index=None):
    """Save a mission completion from an active_mission key. False if unknown."""
    if _save_locked:
        return False
    rec = mission_complete_record(active_mission, total_time, stats)
    if rec is None:
        return False
    flags = dict(rec["flags"])
    if active_mission == "MISSION8":
        route = ""
        try:
            from core.state import STATE as _st_r  # lazy: keep save_system independent at import
            route = str(getattr(_st_r, "m8_route", "") or "").strip().lower()
        except Exception:
            route = ""
        if route not in ("duty", "revenge"):
            slot_flags = get_slot_flags(slot_index)
            route = str(slot_flags.get("m8_route") or "").strip().lower()
        if route == "duty":
            flags["m8_route"] = "duty"
            flags["mission8_duty_complete"] = True
        elif route == "revenge":
            flags["m8_route"] = "revenge"
            flags["mission8_revenge_complete"] = True
    save_mission_complete(
        rec["mission_id"],
        rec["label"],
        rec["total_time"],
        stats=rec["stats"],
        flags=flags,
        slot_index=slot_index,
    )
    return True


def save_mission_complete(mission_id, label, total_time, stats=None, flags=None, slot_index=None):
    if _save_locked:
        return
    idx = _current_slot if slot_index is None else max(0, min(SLOT_COUNT - 1, int(slot_index)))
    data = load_data()
    slot = data["slots"][idx]
    if not slot.get("occupied"):
        slot = _empty_slot(idx)
    merged_flags = dict(slot.get("flags") or {})
    merged_flags.update(flags or {})
    merged_stats = dict(slot.get("stats") or {})
    merged_stats.update(stats or {})
    slot.update({
        "occupied": True,
        "last_completed_mission": mission_id,
        "last_completed_label": label,
        "total_time": total_time,
        "updated_at": int(time.time()),
        "checkpoint": "",
        "progress": "",
        "stats": merged_stats,
        "flags": merged_flags,
    })
    data["slots"][idx] = slot
    data["current_slot"] = idx
    done = {str(m).strip().upper() for m in (data.get("completed_missions") or ()) if str(m).strip()}
    last_idx = _MISSION_ID_TO_INDEX.get(str(mission_id or ""), 0)
    for n in range(1, last_idx + 1):
        done.add(f"MISSION{n}")
    for n in range(1, 9):
        if merged_flags.get(f"mission{n}_complete"):
            done.add(f"MISSION{n}")
    if merged_flags.get("mission8_duty_complete"):
        done.add("MISSION8")
        done.add("MISSION8_DUTY")
    if merged_flags.get("mission8_revenge_complete"):
        done.add("MISSION8")
        done.add("MISSION8_REVENGE")
    data["completed_missions"] = sorted(done)
    save_data(data)
    try:
        from core.state import STATE as _st_new  # lazy: keep save_system independent at import
        _st_new.campaign_choices.clear()
    except Exception:
        pass


def format_timestamp(ts):
    if not ts:
        return "never"
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))
    except Exception:
        return "unknown"


def has_any_save():
    return any(bool(slot.get("occupied")) for slot in load_data().get("slots", []))


# Hydrate the persisted active slot (menu panel correctness across relaunches).
try:
    _current_slot = load_data().get("current_slot", 0)
except Exception:
    _current_slot = 0
