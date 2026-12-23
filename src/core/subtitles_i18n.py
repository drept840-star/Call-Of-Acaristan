"""Display-layer Romanian localization for subtitles, dialogue, radio, and objectives.

Keeps English as the canonical internal text across timelines, dialogue graphs,
mission state, and ``audio.voice`` (which matches ``VO_xxx`` recordings by
normalizing the English string). All translation happens at render time so:

* English voice-over playback is 100% unaffected.
* Switching between ``"en"`` and ``"ro"`` in Settings takes effect live
  without restarting a mission.
* ``src/engine/`` stays pure (no game imports).
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

__all__ = [
    "LANG_CODES",
    "DEFAULT_RO_PATH",
    "lang",
    "is_ro",
    "set_language",
    "reload_table",
    "tr_line",
    "tr_objective",
    "tr_objective_label",
    "tr_choice",
    "tr_briefing",
    "tr_speaker",
    "tr_shown",
]

LANG_CODES = ("en", "ro")

_SPEAKER_PREFIX_RE = re.compile(r"^\s*([A-Z][A-Z0-9 .\-()/]+?):\s*")
_DIST_SUFFIX_RE = re.compile(r"^(.*?)(\s*\(\d+\s*m\)\.?)\s*$")
_SPACE_RE = re.compile(r"\s+")
_PAREN_SUFFIX_RE = re.compile(r"^(.*?)\s*\(([^()]+)\)\s*$")

_SUFFIX_RO = {
    "PA": "PA",
    "RADIO": "RADIO",
    "JAMMED": "BRUIAT",
    "DEGRADED": "DEGRADAT",
    "REPLY": "RĂSPUNS",
}


def _default_ro_path() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        cand = base / "game" / "content" / "strings" / "ro_subtitles.json"
        if cand.exists():
            return cand
        cand2 = base / "src" / "game" / "content" / "strings" / "ro_subtitles.json"
        if cand2.exists():
            return cand2
    return Path(__file__).resolve().parents[1] / "game" / "content" / "strings" / "ro_subtitles.json"


DEFAULT_RO_PATH = _default_ro_path()

_LANG_OVERRIDE: str | None = None
_LOADED = False
_LINES: dict[str, str] = {}
_LINES_NORM: dict[str, str] = {}
_LINE_PATTERNS: list[tuple[re.Pattern[str], str]] = []
_OBJECTIVES: dict[str, str] = {}
_OBJECTIVES_CI: dict[str, str] = {}
_OBJ_PATTERNS: list[tuple[re.Pattern[str], str]] = []
_CHOICES: dict[str, str] = {}
_CHOICES_NORM: dict[str, str] = {}
_BRIEFING: dict[str, str] = {}
_SPEAKERS: dict[str, str] = {}


def _norm_key(text: str) -> str:
    s = (text or "").strip()
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = s.replace(" / ", " ").replace("\n", " ")
    s = s.replace("\u2026", "...")
    s = s.replace("\u2018", "'").replace("\u2019", "'")
    s = s.replace("\u201c", '"').replace("\u201d", '"')
    s = _SPACE_RE.sub(" ", s).strip().lower()
    return s


def lang() -> str:
    """Active subtitle language code: ``'en'`` or ``'ro'``."""
    if _LANG_OVERRIDE in LANG_CODES:
        return _LANG_OVERRIDE
    try:
        from core.user_settings import SETTINGS
        code = getattr(SETTINGS, "subtitle_lang", "en")
        if code in LANG_CODES:
            return code
    except Exception:
        pass
    env = os.environ.get("ACARISTAN_SUBTITLE_LANG", "").strip().lower()
    if env in LANG_CODES:
        return env
    return "en"


def is_ro() -> bool:
    return lang() == "ro"


def set_language(code: str) -> str:
    """Set active subtitle language (``'en'`` or ``'ro'``) and sync SETTINGS."""
    global _LANG_OVERRIDE
    val = str(code or "en").strip().lower()
    if val not in LANG_CODES:
        val = "en"
    _LANG_OVERRIDE = val
    try:
        from core.user_settings import SETTINGS
        SETTINGS.subtitle_lang = val
    except Exception:
        pass
    try:
        from ui import radio as _radio_ui
        _radio_ui._COMMS_CACHE.clear()
    except Exception:
        pass
    return val


def reload_table(path: str | Path | None = None) -> int:
    """Load (or reload) the Romanian translation table; returns line count."""
    global _LOADED
    p = Path(path) if path else DEFAULT_RO_PATH
    _LINES.clear()
    _LINES_NORM.clear()
    _LINE_PATTERNS.clear()
    _OBJECTIVES.clear()
    _OBJECTIVES_CI.clear()
    _OBJ_PATTERNS.clear()
    _CHOICES.clear()
    _CHOICES_NORM.clear()
    _BRIEFING.clear()
    _SPEAKERS.clear()

    if p.exists():
        data = json.loads(p.read_text(encoding="utf-8"))
        for k, v in (data.get("lines") or {}).items():
            ks, vs = str(k), str(v)
            _LINES[ks] = vs
            nk = _norm_key(ks)
            if nk and nk not in _LINES_NORM:
                _LINES_NORM[nk] = vs
        for item in (data.get("line_patterns") or []):
            if isinstance(item, (list, tuple)) and len(item) == 2:
                _LINE_PATTERNS.append((re.compile(str(item[0])), str(item[1])))
        for k, v in (data.get("objectives") or {}).items():
            ks, vs = str(k), str(v)
            _OBJECTIVES[ks] = vs
            _OBJECTIVES_CI[ks.strip().lower()] = vs
        for item in (data.get("objective_patterns") or []):
            if isinstance(item, (list, tuple)) and len(item) == 2:
                _OBJ_PATTERNS.append((re.compile(str(item[0]), re.IGNORECASE), str(item[1])))
        for k, v in (data.get("choices") or {}).items():
            ks, vs = str(k), str(v)
            _CHOICES[ks] = vs
            _CHOICES_NORM[_norm_key(ks)] = vs
        for k, v in (data.get("briefing") or {}).items():
            _BRIEFING[str(k)] = str(v)
        for k, v in (data.get("speakers") or {}).items():
            _SPEAKERS[str(k).strip().upper()] = str(v)

    _LOADED = True
    return len(_LINES)


def _ensure_loaded() -> None:
    if not _LOADED:
        reload_table()


def _match_linebreak_style(src: str, translated: str) -> str:
    """Keep ``\\n`` vs ``' / '`` layout consistent with the source string."""
    if "\n" in src and "\n" not in translated and " / " in translated:
        return translated.replace(" / ", "\n")
    if " / " in src and "\n" in translated and " / " not in translated:
        return translated.replace("\n", " / ")
    if "\n" not in src and " / " not in src and " / " in translated:
        return translated.replace(" / ", " ")
    return translated


def tr_speaker(speaker: str) -> str:
    """Translate generic speaker tags while keeping proper character names intact."""
    if not speaker or not is_ro():
        return speaker or ""
    _ensure_loaded()
    raw = str(speaker).strip()
    up = raw.upper()
    if up in _SPEAKERS:
        return _SPEAKERS[up]
    m = _PAREN_SUFFIX_RE.match(raw)
    if m:
        base_raw, suf_raw = m.group(1).strip(), m.group(2).strip()
        base_tr = _SPEAKERS.get(base_raw.upper(), base_raw)
        suf_tr = _SUFFIX_RO.get(suf_raw.upper(), suf_raw)
        return f"{base_tr} ({suf_tr})"
    return raw


def _tr_body_only(text: str) -> str:
    _ensure_loaded()
    hit = _LINES.get(text)
    if hit is not None:
        return _match_linebreak_style(text, hit)
    stripped = text.strip()
    hit = _LINES.get(stripped)
    if hit is not None:
        return _match_linebreak_style(stripped, hit)
    nk = _norm_key(stripped)
    hit = _LINES_NORM.get(nk)
    if hit is not None:
        return _match_linebreak_style(stripped, hit)
    for rx, repl in _LINE_PATTERNS:
        m = rx.fullmatch(stripped)
        if m:
            return m.expand(repl)
    return text


def tr_line(text: str) -> str:
    """Translate a spoken line, cutscene caption, radio body, or callout."""
    if not text or not is_ro():
        return text or ""
    s = str(text)
    direct = _tr_body_only(s)
    if direct != s:
        return direct
    # Handle combined 'SPEAKER: "body"' or 'SPEAKER: body' form if passed whole.
    m = _SPEAKER_PREFIX_RE.match(s)
    if m:
        sp = m.group(1).strip()
        rest = s[m.end():]
        quoted = len(rest) >= 2 and rest[0] == '"' and rest[-1] == '"'
        inner = rest[1:-1] if quoted else rest
        tr_inner = _tr_body_only(inner)
        if tr_inner != inner:
            sp_tr = tr_speaker(sp)
            return f'{sp_tr}: "{tr_inner}"' if quoted else f"{sp_tr}: {tr_inner}"
    # Unquote bare quoted string if wrapped.
    stripped = s.strip()
    if len(stripped) >= 2 and stripped[0] == '"' and stripped[-1] == '"':
        inner = stripped[1:-1]
        tr_inner = _tr_body_only(inner)
        if tr_inner != inner:
            return f'"{tr_inner}"'
    return s


def _tr_objective_core(text: str) -> str:
    _ensure_loaded()
    s = text.strip()
    if not s:
        return text
    hit = _OBJECTIVES.get(s)
    if hit is not None:
        return hit
    hit = _OBJECTIVES_CI.get(s.lower())
    if hit is not None:
        return hit
    for rx, repl in _OBJ_PATTERNS:
        m = rx.fullmatch(s)
        if m:
            return m.expand(repl)
    # Also try line table (some short directives like 'LISTEN' / 'Brace!' live there too).
    hit = _LINES_NORM.get(_norm_key(s))
    if hit is not None:
        return hit
    return text


def tr_objective(text: str) -> str:
    """Translate a HUD objective string (static or dynamic counter/distance)."""
    if not text or not is_ro():
        return text or ""
    s = str(text)
    # Handle inline prefixes used by walking_sim.py ('OBJECTIVE: ...', 'OVERLOOK: ...').
    for pref, ro_pref in (("OBJECTIVE: ", "OBIECTIV: "), ("OVERLOOK: ", "OBSERVAȚIE: ")):
        if s.startswith(pref):
            body = s[len(pref):]
            return ro_pref + tr_objective(body)
    # Direct match first.
    tr = _tr_objective_core(s)
    if tr != s:
        return tr
    # Handle trailing distance suffix like 'Sprint across the tracks! (42 m).'
    dm = _DIST_SUFFIX_RE.match(s)
    if dm:
        head, tail = dm.group(1), dm.group(2)
        tr_head = _tr_objective_core(head)
        if tr_head != head:
            return tr_head + tail
    return s


def tr_objective_label(label: str | None = None) -> str:
    """Translate the objective banner prefix ('OBJECTIVE: ' -> 'OBIECTIV: ')."""
    if label is None:
        return "OBIECTIV: " if is_ro() else "OBJECTIVE: "
    if is_ro() and label.strip().upper() == "OBJECTIVE:":
        return "OBIECTIV: "
    return label


def tr_choice(text: str) -> str:
    """Translate a dialogue choice prompt or option label."""
    if not text or not is_ro():
        return text or ""
    _ensure_loaded()
    s = str(text)
    hit = _CHOICES.get(s) or _CHOICES.get(s.strip()) or _CHOICES_NORM.get(_norm_key(s))
    if hit is not None:
        return hit
    return tr_line(s)


def tr_briefing(text: str) -> str:
    """Translate a mission briefing heading, field label/value, or objective."""
    if not text or not is_ro():
        return text or ""
    _ensure_loaded()
    s = str(text)
    hit = _BRIEFING.get(s) or _BRIEFING.get(s.strip())
    if hit is not None:
        return hit
    tr_obj = tr_objective(s)
    if tr_obj != s:
        return tr_obj
    return tr_line(s)


def tr_shown(orig_text: str, tr_text: str, shown: int | None,
             total: int | None = None) -> tuple[int, int]:
    """Scale typewriter reveal count from canonical English length to translated length.

    Ensures longer Romanian lines finish revealing in sync with the English
    typewriter / VO duration and are never clipped at the tail.
    """
    tr_len = len(tr_text or "")
    if shown is None:
        return tr_len, tr_len
    orig_len = len(orig_text or "")
    orig_total = orig_len if total is None else int(total)
    if orig_len <= 0 or orig_total <= 0 or shown >= orig_total or shown >= orig_len:
        return tr_len, tr_len
    if shown <= 0:
        return 0, tr_len
    mapped = int(round(shown * tr_len / float(orig_len)))
    return max(0, min(tr_len, mapped)), tr_len
