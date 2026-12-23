"""Upload OS - a retro CRT terminal operating system for the evidence upload.

Replaces the old "hold [E] to upload" mechanic with a full interactive OS:
  1. BOOT     - CRT warm-up, BIOS POST, IPA OS boot screen (~8s, skippable)
  2. LOGIN    - username pre-filled, password field (admin/admin), ENTER to log in
  3. DESKTOP  - 4 clickable icons: EVIDENCE, ACARIZWORK, SYSTEM, LOGS
  4. BROWSER  - Acarizwork browser with URL bar, navigate to upload site
  5. UPLOAD   - file picker (select 3 evidence files), progress bar with status
  6. DONE     - "UPLOAD COMPLETE", then transition back to gameplay

The OS freezes enemies (handled by mission2.game_update when this is active).
Visual style: green phosphor CRT, scanlines, boot text, retro terminal feel.
"""
import math
from engine.core import LEGACY_RNG as _rng_legacy  # RPE6 R6: named 'legacy' rng stream
import pygame

from core.config import (WIDTH, HEIGHT, C_TERMINAL, audio, get_scaled_mouse,
                         letterbox_rect, window_to_canvas)
from core.state import STATE
from engine.core import now_ms as _now_ms  # RPE6 B-001 timebase
from engine.text import T as _T  # RPE6 Phase 4 text table


_FONT_CACHE = {}


def _font(name, size, bold=False, italic=False):
    key = (name, size, bold, italic)
    f = _FONT_CACHE.get(key)
    if f is None:
        f = pygame.font.SysFont(name, size, bold=bold, italic=italic)
        _FONT_CACHE[key] = f
    return f


def _is_mobile_ui():
    try:
        from mobile import is_mobile
        return is_mobile()
    except Exception:
        return False


def _set_mobile_text_input(active):
    try:
        from mobile.platform import set_text_input
        set_text_input(active)
    except Exception:
        pass


# ── OS phase constants ───────────────────────────────────────────────
PHASE_BOOT = "boot"
PHASE_LOGIN = "login"
PHASE_ARM = "arm"                      # M3 only: hold to arm the transmitter
PHASE_DESKTOP = "desktop"
PHASE_BROWSER = "browser"
PHASE_FILE_PICKER = "file_picker"
PHASE_UPLOAD = "upload"
PHASE_DONE = "done"
PHASE_INFO = "info"  # generic info window for EVIDENCE/SYSTEM/LOGS icons

# ── Colors (retro CRT green phosphor) ────────────────────────────────
CRT_BG = (4, 12, 8)            # near-black with green tint
CRT_GREEN = (100, 230, 120)    # bright phosphor green
CRT_DIM_GREEN = (60, 140, 75)  # dim green for borders/secondary text
CRT_BRIGHT = (180, 255, 200)   # brightest green for highlights
CRT_AMBER = (255, 200, 100)    # amber for warnings/status
CRT_RED = (255, 80, 80)        # red for errors/critical
CRT_DARK = (20, 50, 30)        # dark green for inactive elements

# ── Boot sequence lines (BIOS POST style) ────────────────────────────
BOOT_LINES = [
    "IPA BIOS v3.7.2 - (C) 1987 Acaristan State Computing",
    "CPU: KRAP-8088 @ 4.77 MHz  ............  OK",
    "Memory Test: 640K  .....................  OK",
    "Detecting IDE Devices  .................",
    "  > Primary Master: IPA-STORAGE 240K",
    "  > Secondary: Acarizwork Modem 2400 baud",
    "Initializing Network Stack  ...........  OK",
    "Loading IPA OS v3.7.2  .................",
    "",
    "IPA OS v3.7.2 - STATE COMPUTING DIVISION",
    "Unauthorized access is a class-3 offense.",
    "",
]

# ── Desktop icons ────────────────────────────────────────────────────
DESKTOP_ICONS = [
    {"id": "evidence", "label": "EVIDENCE", "desc": "3 files - Route 12 package"},
    {"id": "acarizwork", "label": "ACARIZWORK", "desc": "Network browser"},
    {"id": "system", "label": "SYSTEM", "desc": "IPA OS v3.7.2 - operator"},
    {"id": "logs", "label": "LOGS", "desc": "Radio transmission logs"},
]

# ── Evidence files (for the file picker) ─────────────────────────────
EVIDENCE_FILES = [
    {"name": "decree_47.txt", "size": "2.1K", "desc": "Presidential Decree No. 47"},
    {"name": "auth_chain.log", "size": "4.8K", "desc": "Route 12 auth trace"},
    {"name": "mag_packet.draft", "size": "1.4K", "desc": "Pre-written MAG blame packet"},
]

# ── Upload status messages (rotated during progress) ─────────────────
UPLOAD_STATUS_MESSAGES = [
    "Encrypting evidence package...",
    "Routing through Acarizwork nodes...",
    "Bypassing IPA firewall [layer 1]...",
    "Bypassing IPA firewall [layer 2]...",
    "Uploading to primary mirror...",
    "Replicating to secondary mirrors...",
    "Notifying journalist contacts...",
    "Scrubbing origin trace...",
    "Finalizing transmission...",
]

# ── Content profiles ───────────────────────────────────────────────
# PROFILE_M2 (default) is the Route 12 evidence package. PROFILE_M3 reskins
# the same flow (boot → login → desktop → browser → picker → upload → done)
# for the Broadcast Wing: the Vostral service record cut into the live
# 22:00 address. Table swaps happen in start_upload_os/deactivate_upload_os
# so every reader (draw + click handling) follows without logic changes.
# Internal ids ("evidence", "decree", ...) are unchanged on purpose.
PROFILE_M2 = "m2"
PROFILE_M3 = "m3"

M3_DESKTOP_ICONS = [
    {"id": "evidence", "label": "VOSTRAL", "desc": "service record - 3 files"},
    {"id": "acarizwork", "label": "UPLINK", "desc": "Live feed browser"},
    {"id": "system", "label": "SYSTEM", "desc": "STUDIO OS v3.7.2 - operator"},
    {"id": "logs", "label": "LOGS", "desc": "Broadcast event logs"},
]

M3_EVIDENCE_FILES = [
    {"name": "service_record.txt", "size": "3.3K", "desc": "proves forgery"},
    {"name": "feed_keys.log", "size": "1.9K", "desc": "Studio uplink cipher keys"},
    {"name": "route12_truth.draft", "size": "2.6K", "desc": "Route 12 blame-refuting packet"},
]

M3_UPLOAD_STATUS_MESSAGES = [
    "Seizing studio uplink...",
    "Cutting into the live 22:00 feed...",
    "Spoofing broadcast authorization...",
    "Queuing Vostral service record...",
    "Pushing to transmission buffer...",
    "Overriding IPA program lock...",
    "Syncing to the address slot...",
    "Scrubbing origin trace...",
    "Going live...",
]

M3_INFO_CONTENT = {
    "evidence": {
        "title": "Vostral Package",
        "lines": [
            "Vostral package - 3 files (1 from the Archives, 2 assembled on site):",
            "",
            "  service_record.txt  (3.3K)",
            "  feed_keys.log       (1.9K)",
            "  route12_truth.draft (2.6K)",
            "",
            "The service record proves the career",
            "is fabricated. Balaceanu reads his",
            "address at 22:00 - read it first.",
            "",
            "To go live, open UPLINK and visit the",
            "Live Uplink Portal.",
        ],
    },
    "system": {
        "title": "System Information",
        "lines": [
            "STUDIO OS v3.7.2 (State Computing Division)",
            "",
            "Operator:    operator",
            "Clearance:   Level 2 - Field Operations",
            "Machine:     IPA-STUDIO-03",
            "Location:    Broadcast Wing Control",
            "",
            "CPU:         KRAP-8088 @ 4.77 MHz",
            "Memory:      640K conventional",
            "Storage:     240K (87% full)",
            "Network:     Studio uplink - hardline",
            "",
            "Last boot:   21:41 - 19 minutes ago",
        ],
    },
    "logs": {
        "title": "Broadcast Event Logs",
        "lines": [
            "Recent studio events (decoded):",
            "",
            "21:40  SYSTEM: Uplink cipher rotated.",
            "21:44  SYSTEM: Address rehearsal started.",
            "21:51  SYSTEM: Balaceanu in makeup.",
            "21:55  SYSTEM: Program lock engaged.",
            "21:58  VASILE: Doors are live. Whatever",
            "       you choose, fast.",
            "",
            "Signal quality: STRONG",
            "Program lock:   ENGAGED",
        ],
    },
}

M3_EVIDENCE_DOCS = {
    "decree": {
        "title": "service_record.txt",
        "kind": "decree",
        "header": "MINISTRY OF DEFENSE",
        "subheader": "SERVICE RECORD - BALACEANU, V.",
        "seal_text": "IPA",
        "body_lines": [
            "SERVICE RECORD - EXTRACT",
            "",
            "Subject claims a decorated field career:",
            "two campaigns, three commendations, and",
            "a front-line command along the border.",
            "",
            "Archive audit finds NO deployment orders,",
            "NO unit rosters, and NO commendation",
            "filings under this name. The record was",
            "assembled from blank forms in 2019.",
            "",
            "Conclusion: the career is fabricated.",
        ],
        "footer": "FILED: ARCHIVES - EYES ONLY",
    },
    "auth_chain": {
        "title": "feed_keys.log",
        "kind": "terminal",
        "header": "> ACCESSING STUDIO UPLINK KEYS...",
        "body_lines": [
            "> UPLINK NODE 1: STUDIO DESK - HARDLINE",
            "  > CIPHER: ROTATING - CAPTURED",
            "  > AUTHORIZED: PROGRAM FEED",
            "",
            "> UPLINK NODE 2: MASTER CONTROL - RELAY",
            "  > CIPHER: STATIC - SPOOFED",
            "  > AUTHORIZED: 22:00 ADDRESS SLOT",
            "  > NOTE: PROGRAM LOCK - OVERRIDABLE",
            "",
            "> UPLINK NODE 3: TRANSMITTER - ROOFTOP",
            "  > CIPHER: NONE - OPEN CARRIER",
            "  > AUTHORIZED: LIVE NATIONWIDE",
            "",
            "> TRACE COMPLETE - FEED SEIZED",
        ],
        "footer": "LOG ENDS - 3 NODES TRACED",
    },
    "mag_packet": {
        "title": "route12_truth.draft",
        "kind": "draft",
        "header": "DRAFT - READ ON AIR",
        "body_lines": [
            "TO: THE NATION, LIVE AT 22:00",
            "FROM: THE ARCHIVES",
            "RE: ROUTE 12 - THE RECORD",
            "",
            "Read the following over the live feed:",
            "",
            "1. The Route 12 tanker blast was a KRAP",
            "   operation, not non-state sabotage.",
            "",
            "2. The blame packet was pre-written",
            "   before the site cooled.",
            "",
            "3. The operator named tonight is",
            "   innocent. The record proves it.",
            "",
            "4. The service record on this disk",
            "   proves the career is a forgery.",
        ],
        "footer": "DRAFT v1 - READ IT LIVE",
    },
}

M3_BROWSER_PAGES = {
    "news": {
        "title": "Acarizwork State News Network",
        "url": "acarizwork.net/news",
        "lines": [
            ("TONIGHT", "BALACEANU ADDRESSES THE NATION LIVE AT 22:00", CRT_BRIGHT),
            ("", "PRESIDENT'S OFFICE: ROUTE 12 NAMING AT 22:00", CRT_GREEN),
            ("", "", None),
            ("", "ACARISTAN CITY - The Prime Minister takes to the", CRT_GREEN),
            ("", "state studio tonight to close, in his words, \"the", CRT_GREEN),
            ("", "matter of Route 12.\" The address airs on all", CRT_GREEN),
            ("", "channels. Attendance, as ever, is mandatory.", CRT_GREEN),
            ("", "", None),
            ("", "\"The prisoner is contained,\" his office stated.", CRT_DIM_GREEN),
            ("", "The prisoner, it seems, disagrees.", CRT_DIM_GREEN),
            ("", "", None),
            ("ALERT", "All uplink terminals are locked for the address.", CRT_AMBER),
            ("", "Report suspicious activity to your local IPA office.", CRT_DIM_GREEN),
        ],
    },
    "weather": {
        "title": "Acaristan Meteorological Service",
        "url": "acarizwork.net/weather",
        "lines": [
            ("", "ACARISTAN METEOROLOGICAL SERVICE", CRT_BRIGHT),
            ("", "Official State Weather Forecast", CRT_DIM_GREEN),
            ("", "", None),
            ("FORECAST", "100% CHANCE OF SURVEILLANCE - INDEFINITELY", CRT_AMBER),
            ("", "", None),
            ("", "Temperature:    14°C (feels like being watched)", CRT_GREEN),
            ("", "Humidity:       87% (oppression index: HIGH)", CRT_GREEN),
            ("", "Wind:           Variable, shifting to cover your position", CRT_GREEN),
            ("", "Visibility:     Moderate, impaired by state media fog", CRT_GREEN),
            ("", "", None),
            ("", "Extended forecast: More of the same. Always more of the same.", CRT_DIM_GREEN),
        ],
    },
    "forum": {
        "title": "Acarizwork Citizen Discussion Boards",
        "url": "acarizwork.net/forum",
        "lines": [
            ("", "ACARIZWORK CITIZEN DISCUSSION BOARDS", CRT_BRIGHT),
            ("", "Moderated by the Ministry of Information", CRT_DIM_GREEN),
            ("", "", None),
            ("SUSPENDED", "THIS BOARD HAS BEEN SUSPENDED BY ORDER", CRT_RED),
            ("SUSPENDED", "OF THE MINISTRY OF INFORMATION", CRT_RED),
            ("", "", None),
            ("", "Last message before suspension (21:47):", CRT_DIM_GREEN),
            ("", "  \"Is the address really live? Who controls", CRT_GREEN),
            ("", "   the studio feed tonight?\"", CRT_GREEN),
            ("", "  [POST REMOVED BY MODERATOR]", CRT_RED),
        ],
    },
    "freedom": {
        "title": "",
        "url": "acarizwork.net/freedom",
        "lines": [
            ("", "", None),
            ("", "", None),
            ("", "", None),
            ("", "The Acaristan people remember.", CRT_BRIGHT),
            ("", "", None),
            ("", "", None),
            ("", "This page will not be here when you return.", CRT_DIM_GREEN),
        ],
    },
}

# ── Profile tables ──────────────────────────────────────────────────
# M3 runs a STUDIO terminal, not a Route 12 office box: a transmitter POST,
# a pre-armed station key, and a "go live" arm step that has no M2 analogue.
M3_BOOT_LINES = [
    "STUDIO OS v3.7.2 - BROADCAST WING TERMINAL",
    "CPU: KRAP-8088 @ 4.77 MHz  ............  OK",
    "Memory Test: 640K  .....................  OK",
    "Detecting Feed Devices  .................",
    "  > Studio Desk (CAM 3) ..............  LIVE",
    "  > Master Control (RELAY) ............  LOCKED",
    "  > Rooftop Transmitter ...............  READY",
    "Attaching to state address slot 22:00 ..",
    "  > PROGRAM LOCK: ENGAGED (State Computing)",
    "  > LOCAL OVERRIDE AVAILABLE",
    "",
    "UPLINK TERMINAL // CAM 3 // ON RESERVE",
    "Traffic in this wing is monitored.",
]

_TABLE_NAMES = ("DESKTOP_ICONS", "EVIDENCE_FILES", "UPLOAD_STATUS_MESSAGES",
                "INFO_CONTENT", "EVIDENCE_DOCS", "BROWSER_PAGES")


def _prof(m2_value, m3_value):
    """Profile-aware inline string: M3 broadcast reskin when active."""
    return m3_value if _os_profile == PROFILE_M3 else m2_value


def _boot_lines():
    return M3_BOOT_LINES if _os_profile == PROFILE_M3 else BOOT_LINES


# ── State (module-level, reset by start_upload_os) ───────────────────
_os_profile = PROFILE_M2  # active content profile ("m2" or "m3")
_saved_tables = {}  # original tables stashed while the M3 profile is installed
_os_active = False
_os_phase = PHASE_BOOT
_os_timer = 0          # frames in current phase
_boot_lines_shown = 0  # how many boot lines have appeared
_boot_line_ages = {}   # line index → frames since appeared (for afterglow)
_login_password = ""   # typed password
_login_error = ""      # error message on failed login
_login_attempts = 0    # failed login attempts (for lockout)
_login_lockout_timer = 0  # frames remaining locked (0 = not locked)
_browser_url = "acarizwork.net"  # current URL (also the editable text)
_browser_page = "home"  # "home", "upload", "news", "weather", "forum", "freedom"
_url_editing = False   # is the URL bar being edited?
_url_cursor_visible = True  # blinking cursor in URL bar
_file_picker_selected = set()  # selected file indices
_upload_progress = 0.0  # 0.0 to 1.0
_upload_status_idx = 0
_upload_intrusion_active = False  # IPA counter-intrusion popup showing?
_upload_intrusion_timer = 0  # frames the popup has been showing
_upload_intrusions_triggered = set()  # which thresholds (0.4, 0.7) have fired
_done_timer = 0
_info_content = None  # which info window is open: "evidence", "system", or "logs"
_info_sub = None  # sub-content within an info window (e.g. "decree", "network", "display")
_state_broadcast_timer = 300 * 60  # 5:00 countdown (frames at 60fps)
_modem_played = False  # has the modem sound started for this upload?
_crt_whine_played = False  # has the boot whine played?
_vasile_warning_played = False  # has Vasile's 50% warning played? (checked by mission2)
# Start menu + Run dialog state
_start_menu_open = False
_start_submenu = None  # "programs", "documents", "settings", or None
_run_dialog_open = False
_run_dialog_text = ""
_run_cursor_visible = True
# Double-click detection for file manager
_last_click_time = 0
_last_clicked_file = -1
# Waveform visualizer bars (for LOGS window)
_waveform_bars = [0.0] * 40  # 40 bars, each 0.0 to 1.0
# M3 transmitter-arm step: hold to arm the studio uplink before the desktop.
_arm_progress = 0.0
_arm_holding = False
_arm_lost = False


# ── Info window content ──────────────────────────────────────────────
INFO_CONTENT = {
    "evidence": {
        "title": "Evidence Files",
        "lines": [
            "3 evidence files recovered from Route 12:",
            "",
            "  decree_47.txt       (2.1K)",
            "  auth_chain.log      (4.8K)",
            "  mag_packet.draft    (1.4K)",
            "",
            "These files document the IPA conspiracy:",
            "Retardovici -> Balaceanu -> Vasile (KRAP liaison) -> forged MAG node.",
            "",
            "To upload, open ACARIZWORK and visit the",
            "Public Evidence Portal.",
        ],
    },
    "system": {
        "title": "System Information",
        "lines": [
            "IPA OS v3.7.2 (State Computing Division)",
            "",
            "Operator:    operator",
            "Clearance:   Level 2 - Field Operations",
            "Machine:     IPA-WORKSTATION-12",
            "Location:    Route 12 Control Building",
            "",
            "CPU:         KRAP-8088 @ 4.77 MHz",
            "Memory:      640K conventional",
            "Storage:     240K (87% full)",
            "Network:     Acarizwork Modem 2400 baud",
            "",
            "Last boot:   03:12 - 35 minutes ago",
        ],
    },
    "logs": {
        "title": "Radio Transmission Logs",
        "lines": [
            "Recent radio transmissions (decoded):",
            "",
            "03:42  VASILE: Balaceanu logistics. Not MAG.",
            "03:44  VASILE: Hidden detonator! Run to shelter!",
            "03:47  SYSTEM: Tanker detonation detected.",
            "03:48  VASILE: [signal degraded]",
            "03:51  VASILE: You made it. Control building.",
            "03:53  SYSTEM: Evidence files recovered (3/3)",
            "",
            "Signal quality: DEGRADED",
            "Comms status:   INTERMITTENT",
        ],
    },
}


# ── Browser page content (for the non-upload pages) ──────────────────
BROWSER_PAGES = {
    "news": {
        "title": "Acarizwork State News Network",
        "url": "acarizwork.net/news",
        "lines": [
            ("BREAKING", "TANKER EXPLOSION ON ROUTE 12 - KRAP BLAMES NON-STATE ACTORS", CRT_BRIGHT),
            ("", "", None),
            ("", "Route 12, ACARISTAN - A fuel tanker detonated on the", CRT_GREEN),
            ("", "Route 12 corridor early this morning, causing significant", CRT_GREEN),
            ("", "structural damage. KRAP officials attribute the blast to", CRT_GREEN),
            ("", "\"non-state saboteurs\" and deny any operational involvement.", CRT_GREEN),
            ("", "", None),
            ("", "\"The explosion was caused by hostile elements intent on", CRT_DIM_GREEN),
            ("", "destabilizing the region,\" a KRAP spokesperson stated.", CRT_DIM_GREEN),
            ("", "", None),
            ("ALERT", "Citizens are advised to avoid the Route 12 area.", CRT_AMBER),
            ("", "Report suspicious activity to your local IPA office.", CRT_DIM_GREEN),
        ],
    },
    "weather": {
        "title": "Acaristan Meteorological Service",
        "url": "acarizwork.net/weather",
        "lines": [
            ("", "ACARISTAN METEOROLOGICAL SERVICE", CRT_BRIGHT),
            ("", "Official State Weather Forecast", CRT_DIM_GREEN),
            ("", "", None),
            ("FORECAST", "100% CHANCE OF SURVEILLANCE - INDEFINITELY", CRT_AMBER),
            ("", "", None),
            ("", "Temperature:    14°C (feels like being watched)", CRT_GREEN),
            ("", "Humidity:       87% (oppression index: HIGH)", CRT_GREEN),
            ("", "Wind:           Variable, shifting to cover your position", CRT_GREEN),
            ("", "Visibility:     Moderate, impaired by state media fog", CRT_GREEN),
            ("", "", None),
            ("", "Extended forecast: More of the same. Always more of the same.", CRT_DIM_GREEN),
        ],
    },
    "forum": {
        "title": "Acarizwork Citizen Discussion Boards",
        "url": "acarizwork.net/forum",
        "lines": [
            ("", "ACARIZWORK CITIZEN DISCUSSION BOARDS", CRT_BRIGHT),
            ("", "Moderated by the Ministry of Information", CRT_DIM_GREEN),
            ("", "", None),
            ("SUSPENDED", "THIS BOARD HAS BEEN SUSPENDED BY ORDER", CRT_RED),
            ("SUSPENDED", "OF THE MINISTRY OF INFORMATION", CRT_RED),
            ("", "", None),
            ("", "Pursuant to Decree No. 47, all citizen discussion", CRT_DIM_GREEN),
            ("", "platforms are suspended pending review of content", CRT_DIM_GREEN),
            ("", "compliance with state security objectives.", CRT_DIM_GREEN),
            ("", "", None),
            ("", "Last message before suspension (03:41):", CRT_DIM_GREEN),
            ("", "  \"Did anyone else hear that explosion on Route 12?\"", CRT_GREEN),
            ("", "  [POST REMOVED BY MODERATOR]", CRT_RED),
        ],
    },
    "freedom": {
        "title": "",
        "url": "acarizwork.net/freedom",
        "lines": [
            ("", "", None),
            ("", "", None),
            ("", "", None),
            ("", "The Acaristan people remember.", CRT_BRIGHT),
            ("", "", None),
            ("", "", None),
            ("", "This page will not be here when you return.", CRT_DIM_GREEN),
        ],
    },
}


def _get_radio_log_lines():
    """Pull actual radio transmissions from STATE for the LOGS info window.

    Returns a list of (prefix, text, color) tuples. If STATE isn't available
    (e.g. import fails), falls back to the static canned content.
    """
    try:
        # Last transmissions from the radio widget (T6), as
        # (speaker, body, color).
        from ui.radio import recent_lines
        pinned = [(spk or "", body or "", col or CRT_GREEN)
                  for spk, body, col in recent_lines(10)]
        if pinned:
            # Take the last 10 messages (most recent).
            return pinned[-10:]
    except Exception:
        pass
    # Fallback: static content from INFO_CONTENT.
    return None


# ── Evidence document content (for the document viewer) ──────────────
# Each document has a "kind" that determines how it's rendered:
#   "decree"    → official letterhead with seal
#   "terminal"  → green-on-black terminal log
#   "draft"     → typewritten draft with redactions
EVIDENCE_DOCS = {
    "decree": {
        "title": "decree_47.txt",
        "kind": "decree",
        "header": "OFFICE OF THE PRESIDENT",
        "subheader": "ACARISTAN REPUBLIC",
        "seal_text": "IPA",
        "body_lines": [
            "DECREE NO. 47",
            "",
            "By the authority vested in the Office of the President,",
            "the Regional Coalition for Defense and Peace (KRAP) is",
            "hereby authorized to conduct stabilization operations",
            "along the Route 12 corridor.",
            "",
            "All liability for collateral outcomes shall be attributed",
            "to non-state actors. This decree is effective immediately",
            "and supersedes all prior determinations.",
            "",
            "Sebastian Retardovici",
            "President of Acaristan",
        ],
        "footer": "FILED: 03/14 - STATE ARCHIVE - CLASSIFIED",
    },
    "auth_chain": {
        "title": "auth_chain.log",
        "kind": "terminal",
        "header": "> ACCESSING AUTHORIZATION CHAIN...",
        # Four nodes, in the order the order was actually given: the President
        # signs the cover, the Prime Minister countersigns the frame, the KRAP
        # liaison signs the convoy movement order, and the MAG node is forged.
        # Vasile's name sits here from M2 on purpose - the M6 reveal ("Route 12
        # went out on your code") pays this line back.
        "body_lines": [
            "> AUTH NODE 1: RETARDOVICI, S. - PRESIDENTIAL",
            "  > CLEARANCE: OMEGA - UNLIMITED",
            "  > AUTHORIZED: DECREE 47 SIGNATURE",
            "",
            "> AUTH NODE 2: BALACEANU, V. - PRIME MINISTER",
            "  > CLEARANCE: DELTA - CABINET",
            "  > AUTHORIZED: ROUTE 12 FRAME-UP (COUNTER-SIGNED)",
            "",
            "> AUTH NODE 3: VASILE, C. - KRAP LIAISON",
            "  > CLEARANCE: GAMMA - CORRIDOR",
            "  > AUTHORIZED: ROUTE 12 OPERATIONS",
            "  > NOTE: CONVOY MOVEMENT ORDER - NOT MAG",
            "",
            "> AUTH NODE 4: [REDACTED] - MAG FORWARD OPERATIONS",
            "  > CLEARANCE: [REDACTED]",
            "  > AUTHORIZED: [REDACTED]",
            "  > WARNING: AUTH CHAIN FORGED - SEE DECREE 47",
            "",
            "> TRACE COMPLETE - CHAIN INTEGRITY: COMPROMISED",
        ],
        "footer": "LOG ENDS - 4 NODES TRACED",
    },
    "mag_packet": {
        "title": "mag_packet.draft",
        "kind": "draft",
        "header": "DRAFT - DO NOT DISTRIBUTE",
        "body_lines": [
            "TO: MAG REGIONAL COMMAND",
            "FROM: [REDACTED]",
            "RE: ROUTE 12 FRAMING PACKAGE",
            "",
            "Per Decree 47, the following narrative is authorized",
            "for distribution to state media assets:",
            "",
            "1. The Route 12 tanker explosion was caused by",
            "   non-state saboteurs affiliated with [REDACTED].",
            "",
            "2. KRAP forces acted in self-defense.",
            "",
            "3. The operator known as [REDACTED] is to be designated",
            "   a class-1 hostile and held responsible.",
            "",
            "4. No MAG personnel were present at the site.",
            "   (AUTH CHAIN REFUTES - SEE auth_chain.log)",
        ],
        "footer": "DRAFT v3 - NOT SENT - EVIDENCE OF CONSPIRACY",
    },
}


# ── Control Panel sub-window content ─────────────────────────────────
CONTROL_PANEL_ITEMS = [
    {"id": "display", "label": "Display", "icon": "D", "desc": "Resolution, brightness"},
    {"id": "sound", "label": "Sound", "icon": "S", "desc": "Volume, mute"},
    {"id": "network", "label": "Network", "icon": "N", "desc": "Acarizwork modem"},
    {"id": "security", "label": "Security", "icon": "X", "desc": "Clearance, personnel"},
    {"id": "about", "label": "About", "icon": "i", "desc": "System information"},
]


def start_upload_os(profile=PROFILE_M2):
    """Activate the upload OS. Called when player presses [E] at the upload terminal.

    Args:
        profile: PROFILE_M2 (Route 12 evidence, default) or PROFILE_M3
            (Broadcast Wing Vostral reskin). The M3 tables are installed over
            the module globals and restored on deactivate.
    """
    global _os_profile
    global _os_active, _os_phase, _os_timer, _boot_lines_shown, _boot_line_ages
    global _login_password, _login_error, _login_attempts, _login_lockout_timer
    global _browser_url, _browser_page, _file_picker_selected
    global _upload_progress, _upload_status_idx, _done_timer, _info_content
    global _url_editing, _url_cursor_visible
    global _upload_intrusion_active, _upload_intrusion_timer, _upload_intrusions_triggered
    global _state_broadcast_timer, _modem_played, _crt_whine_played, _vasile_warning_played
    global _info_sub, _start_menu_open, _start_submenu
    global _run_dialog_open, _run_dialog_text, _run_cursor_visible
    global _last_click_time, _last_clicked_file, _waveform_bars
    global _arm_progress, _arm_holding, _arm_lost
    _os_profile = profile
    if profile == PROFILE_M3:
        _install_m3_tables()
    _arm_progress = 0.0
    _arm_holding = False
    _arm_lost = False
    _os_active = True
    _os_phase = PHASE_BOOT
    _os_timer = 0
    _boot_lines_shown = 0
    _boot_line_ages = {}
    _login_password = ""
    _login_error = ""
    _login_attempts = 0
    _login_lockout_timer = 0
    _browser_url = "acarizwork.net"
    _browser_page = "home"
    _url_editing = False
    _url_cursor_visible = True
    _file_picker_selected = set()
    _upload_progress = 0.0
    _upload_status_idx = 0
    _done_timer = 0
    _info_content = None
    _info_sub = None
    _upload_intrusion_active = False
    _upload_intrusion_timer = 0
    _upload_intrusions_triggered = set()
    _state_broadcast_timer = 300 * 60  # 5:00 countdown
    _modem_played = False
    _crt_whine_played = False
    _vasile_warning_played = False
    _start_menu_open = False
    _start_submenu = None
    _run_dialog_open = False
    _run_dialog_text = ""
    _run_cursor_visible = True
    _last_click_time = 0
    _last_clicked_file = -1
    _waveform_bars = [0.0] * 40
    # CRT power-on whine - plays over the green warm-up flash.
    audio.play("crt_whine", volume=0.3)
    audio.play("terminal_glitch", volume=0.4)
    _crt_whine_played = True
    # Hide the system cursor - the OS draws its own custom CRT-green arrow.
    pygame.mouse.set_visible(False)
    if profile == PROFILE_M3:
        # The station key is already on the pad; ENTER is all it takes. Set
        # after the reset block above, which clears the field.
        _login_password = "VOSTRAL"


def _install_m3_tables():
    """Install the M3 broadcast tables over the module globals (saved first)."""
    for name in _TABLE_NAMES:
        if name not in _saved_tables:
            _saved_tables[name] = globals()[name]
        globals()[name] = globals()["M3_" + name]


def _restore_tables():
    """Restore tables stashed by _install_m3_tables (no-op for M2 sessions)."""
    for name, value in _saved_tables.items():
        globals()[name] = value
    _saved_tables.clear()


def deactivate_upload_os():
    """Deactivate the OS and play the CRT power-off thunk.

    Called by mission2.py when the upload completes (after the DONE phase).
    Restores the system cursor.
    """
    global _os_active, _os_profile
    _os_active = False
    _os_profile = PROFILE_M2
    _restore_tables()
    _set_mobile_text_input(False)
    audio.play("crt_thunk", volume=0.5)
    pygame.mouse.set_visible(True)


def is_upload_os_active():
    """Returns True if the upload OS is currently active (gameplay should freeze)."""
    return _os_active


def is_upload_complete():
    """Returns True if the upload has completed and the OS should hand off to gameplay."""
    return _os_phase == PHASE_DONE and _done_timer > 180


def update_upload_os(keys, mouse_pos):
    """Advance the upload OS by one frame.

    Args:
        keys: pygame.key.get_pressed() result (for hotkeys).
        mouse_pos: (x, y) current mouse position.

    Note: click events are dispatched through handle_upload_os_event()
    by the main event loop in acaristan.py. This function only handles
    frame-based progression (boot reveal, upload progress bar, done timer).
    """
    global _os_timer, _boot_lines_shown, _os_phase, _boot_line_ages
    global _upload_progress, _upload_status_idx, _done_timer
    global _login_lockout_timer, _url_cursor_visible
    global _upload_intrusion_active, _upload_intrusion_timer
    global _upload_intrusions_triggered, _state_broadcast_timer, _modem_played
    global _waveform_bars, _run_cursor_visible
    global _arm_progress, _arm_holding, _arm_lost

    if not _os_active:
        return

    _os_timer += 1

    # ── URL + Run dialog cursor blink (every 30 frames = 0.5s) ──
    if _os_timer % 30 == 0:
        _url_cursor_visible = not _url_cursor_visible
        _run_cursor_visible = not _run_cursor_visible

    # ── Waveform visualizer animation (for LOGS window) ──
    # Each bar drifts toward a new random target, giving a smooth
    # audio-waveform feel. Bars near the center are taller (louder).
    for i in range(len(_waveform_bars)):
        center_weight = 1.0 - abs(i - len(_waveform_bars) / 2) / (len(_waveform_bars) / 2)
        target = _rng_legacy.random() * (0.3 + 0.7 * center_weight)
        _waveform_bars[i] = _waveform_bars[i] * 0.7 + target * 0.3

    # ── Login lockout countdown ──
    if _login_lockout_timer > 0:
        _login_lockout_timer -= 1

    # ── State broadcast countdown (ticks during UPLOAD + DONE) ──
    if _os_phase in (PHASE_UPLOAD, PHASE_DONE) and _state_broadcast_timer > 0:
        _state_broadcast_timer -= 1

    if _os_phase == PHASE_BOOT:
        # Reveal boot lines progressively (1 line every 18 frames = 0.3s).
        target_lines = min(len(_boot_lines()), _os_timer // 18)
        if target_lines > _boot_lines_shown:
            _boot_lines_shown = target_lines
            _boot_line_ages[_boot_lines_shown - 1] = 0  # age starts at 0
            audio.play("type_tick", volume=0.15)
        # Age all shown boot lines (for phosphor afterglow).
        for i in range(_boot_lines_shown):
            _boot_line_ages[i] = _boot_line_ages.get(i, 999) + 1
        # Auto-advance to login after all lines shown + 1s pause.
        if _boot_lines_shown >= len(_boot_lines()) and _os_timer > len(_boot_lines()) * 18 + 60:
            _os_phase = PHASE_LOGIN
            _os_timer = 0

    elif _os_phase == PHASE_LOGIN:
        pass

    elif _os_phase == PHASE_ARM:
        # Hold-to-arm the studio uplink (M3 only). Releasing resets the bar,
        # so it cannot be left half-cocked.
        if _arm_holding and not _arm_lost:
            _arm_progress = min(1.0, _arm_progress + 1.0 / 150.0)
            if _arm_progress >= 1.0:
                _os_phase = PHASE_DESKTOP
                _os_timer = 0
                _arm_holding = False
                try:
                    audio.play("terminal_glitch", volume=0.4)
                except Exception:
                    pass
        else:
            if _arm_progress > 0.0:
                _arm_progress = max(0.0, _arm_progress - 1.0 / 90.0)

    elif _os_phase == PHASE_DESKTOP:
        pass

    elif _os_phase == PHASE_BROWSER:
        pass

    elif _os_phase == PHASE_FILE_PICKER:
        pass

    elif _os_phase == PHASE_UPLOAD:
        # ── Modem dial-up sound at the start of upload ──
        if not _modem_played:
            audio.play("modem_dialup", volume=0.35)
            _modem_played = True

        # ── IPA counter-intrusion popups at 40% and 70% ──
        # When progress crosses 0.4 or 0.7, fire an intrusion popup.
        # The popup pauses upload progress until dismissed.
        if not _upload_intrusion_active:
            for threshold in (0.4, 0.7):
                if threshold not in _upload_intrusions_triggered and _upload_progress >= threshold:
                    _upload_intrusion_active = True
                    _upload_intrusion_timer = 0
                    _upload_intrusions_triggered.add(threshold)
                    audio.play("terminal_glitch", volume=0.5)
                    break

        # ── Upload progress (paused during intrusion popups) ──
        if not _upload_intrusion_active:
            _upload_progress = min(1.0, _upload_progress + 1 / 720)
            target_idx = min(len(UPLOAD_STATUS_MESSAGES) - 1,
                             int(_upload_progress * len(UPLOAD_STATUS_MESSAGES)))
            if target_idx > _upload_status_idx:
                _upload_status_idx = target_idx
                audio.play("type_tick", volume=0.2)
            if _upload_progress >= 1.0:
                _os_phase = PHASE_DONE
                _os_timer = 0
                _done_timer = 0
                audio.play("mission_complete", volume=0.5)
        else:
            _upload_intrusion_timer += 1

    elif _os_phase == PHASE_DONE:
        _done_timer += 1


def _navigate_to_url(url):
    """Parse a typed URL and navigate to the matching browser page.

    Supports: acarizwork.net, /news, /weather, /upload, /forum, /freedom.
    Unknown URLs show a "PAGE NOT FOUND" style result (falls back to home).
    """
    global _browser_page, _browser_url
    url = url.strip().lower()
    # Strip protocol prefix if present.
    for prefix in ("http://", "https://", "www."):
        if url.startswith(prefix):
            url = url[len(prefix):]
    # Match known pages.
    if "freedom" in url:
        _browser_page = "freedom"
    elif "news" in url:
        _browser_page = "news"
    elif "weather" in url:
        _browser_page = "weather"
    elif "forum" in url:
        _browser_page = "forum"
    elif "upload" in url:
        _browser_page = "upload"
    else:
        _browser_page = "home"
    _browser_url = url if url else "acarizwork.net"


def _draw_chromatic_text(surface, font, text, pos, color, offset=1):
    """Render text with a subtle chromatic aberration (R left, B right).

    Only worth using for bright/highlight text - body text is too small
    for the effect to read. The offset is 1px by default.
    """
    # Red shadow (offset left).
    r_surf = font.render(text, True, (min(255, color[0]), max(0, color[1] - 60), max(0, color[2] - 60)))
    r_surf.set_alpha(120)
    surface.blit(r_surf, (pos[0] - offset, pos[1]))
    # Blue shadow (offset right).
    b_surf = font.render(text, True, (max(0, color[0] - 60), max(0, color[1] - 60), min(255, color[2] + 40)))
    b_surf.set_alpha(120)
    surface.blit(b_surf, (pos[0] + offset, pos[1]))
    # Main text.
    main = font.render(text, True, color)
    surface.blit(main, pos)


def _draw_radial_vignette(surface):
    """Draw a radial CRT vignette (darker corners, bright center).

    Replaces the old rectangular vignette (40 nested rectangles) with a
    single radial gradient surface. Sells the curved CRT glass.
    """
    # Create the vignette once per frame (cheap enough at 1000x700).
    vignette = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    cx, cy = WIDTH // 2, HEIGHT // 2
    max_dist = math.hypot(cx, cy)
    # Draw concentric circles from outside in, increasing alpha.
    steps = 30
    for i in range(steps):
        t = i / steps  # 0 = center, 1 = corner
        radius = int(max_dist * (1 - t * 0.3))
        alpha = int(80 * t * t)  # quadratic falloff
        if alpha > 0:
            pygame.draw.circle(vignette, (0, 10, 5, alpha), (cx, cy), radius)
    surface.blit(vignette, (0, 0))


def _draw_custom_cursor(surface):
    """Draw a pixel-art CRT-green arrow cursor at the mouse position.

    The system cursor is hidden (set in start_upload_os). This draws a
    retro 1-bit arrow with a phosphor glow, matching the OS aesthetic.
    """
    mx, my = get_scaled_mouse()
    # Arrow outline (pixel art style - each pixel is 2x2 for visibility).
    p = 2  # pixel size
    # Arrow shape (1 = filled, 0 = empty):
    arrow = [
        [1, 0, 0, 0, 0, 0, 0],
        [1, 1, 0, 0, 0, 0, 0],
        [1, 1, 1, 0, 0, 0, 0],
        [1, 1, 1, 1, 0, 0, 0],
        [1, 1, 1, 1, 1, 0, 0],
        [1, 1, 1, 1, 1, 1, 0],
        [1, 1, 1, 1, 1, 1, 1],
        [1, 1, 0, 1, 1, 1, 0],
        [0, 0, 0, 1, 1, 1, 0],
        [0, 0, 0, 0, 1, 0, 0],
    ]
    # Draw glow first (offset copies at low alpha).
    glow_surf = pygame.Surface((7 * p + 6, 10 * p + 6), pygame.SRCALPHA)
    for gy in range(len(arrow)):
        for gx in range(len(arrow[gy])):
            if arrow[gy][gx]:
                pygame.draw.rect(glow_surf, (*CRT_BRIGHT, 60),
                                 (gx * p + 3, gy * p + 3, p + 2, p + 2))
    surface.blit(glow_surf, (mx - 3, my - 3))
    # Draw solid arrow.
    for gy in range(len(arrow)):
        for gx in range(len(arrow[gy])):
            if arrow[gy][gx]:
                pygame.draw.rect(surface, CRT_BRIGHT,
                                 (mx + gx * p, my + gy * p, p, p))


def _canvas_pos(pos):
    """Map a window-space point (``event.pos``) into the 1000x700 canvas.

    Delegates to ``core.config.window_to_canvas`` so non-uniform mobile fill
    modes (WIDE 16:9 / FULL 19.5:9) map X and Y independently with zero drift.
    """
    cx, cy = window_to_canvas(pos[0], pos[1])
    return (max(0, min(WIDTH - 1, cx)), max(0, min(HEIGHT - 1, cy)))


def handle_upload_os_event(event):
    """Handle a pygame event (keyboard/mouse) for the upload OS.

    Returns True if the event was consumed by the OS, False otherwise.
    """
    global _os_phase, _os_timer, _login_password, _login_error
    global _browser_url, _browser_page, _file_picker_selected
    global _upload_progress, _upload_status_idx, _info_content
    global _login_attempts, _login_lockout_timer
    global _url_editing, _upload_intrusion_active, _done_timer
    global _info_sub, _start_menu_open, _start_submenu
    global _run_dialog_open, _run_dialog_text
    global _last_click_time, _last_clicked_file
    global _arm_progress, _arm_holding, _arm_lost

    if not _os_active:
        return False

    # ── BOOT: SPACE to skip ──
    if _os_phase == PHASE_BOOT:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return "pause"
        if ((event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE)
                or (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1)):
            _os_phase = PHASE_LOGIN
            _os_timer = 0
            return True
        return True  # consume all events during boot

    # ── LOGIN: type password, ENTER to submit (with lockout) ──
    if _os_phase == PHASE_LOGIN:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return "pause"
        # If locked out, reject all input except ESC (which pauses above).
        if _login_lockout_timer > 0:
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN,
                                       unicode="\r", mod=0)
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_RETURN or event.key == pygame.K_KP_ENTER:
                if _login_password.lower() in ("admin", "admin/admin", "", "vostral"):
                    # M3 detours through the transmitter-arm step: going live
                    # is a deliberate act here, not a login.
                    _os_phase = (PHASE_ARM if _os_profile == PROFILE_M3
                                 else PHASE_DESKTOP)
                    _os_timer = 0
                    _login_attempts = 0  # reset on success
                    audio.play("menu_click", volume=0.4)
                else:
                    _login_attempts += 1
                    if _login_attempts >= 3:
                        _login_error = "ACCOUNT LOCKED - 10s"
                        _login_lockout_timer = 600  # 10 seconds at 60fps
                        audio.play("empty_click", volume=0.4)
                    else:
                        _login_error = f"ACCESS DENIED - Invalid credentials ({_login_attempts}/3)"
                        audio.play("empty_click", volume=0.3)
                return True
            elif event.key == pygame.K_BACKSPACE:
                _login_password = _login_password[:-1]
                _login_error = ""
                return True
            elif event.unicode and event.unicode.isprintable() and len(_login_password) < 20:
                _login_password += event.unicode
                _login_error = ""
                audio.play("type_tick", volume=0.15)
                return True
        return True

    # ── UPLOAD: intrusion popup dismissal ──
    if _os_phase == PHASE_UPLOAD and _upload_intrusion_active:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return "pause"
        if event.type == pygame.KEYDOWN or (
            event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
        ):
            _upload_intrusion_active = False
            audio.play("menu_click", volume=0.4)
        return True  # consume all events while the popup is up

    # ── ARM: hold [SPACE] or press-and-hold screen to arm transmitter (M3 only) ──
    if _os_phase == PHASE_ARM:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            _arm_holding = False
            return "pause"
        if (
            (event.type == pygame.KEYDOWN and event.key in (
                pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER))
            or (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1)
        ):
            if not _arm_holding:
                _arm_lost = False
            _arm_holding = True
            return True
        if (
            (event.type == pygame.KEYUP and event.key in (
                pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER))
            or (event.type == pygame.MOUSEBUTTONUP and event.button == 1)
        ):
            _arm_holding = False
            _arm_lost = True
            return True
        return True

    # ── Run dialog (modal over desktop) ──
    if _os_phase == PHASE_DESKTOP and _run_dialog_open:
        # Mouse clicks on OK / Cancel buttons.
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = _canvas_pos(event.pos)
            # Button positions (must match _draw_run_dialog).
            dw, dh = 420, 140
            dx = WIDTH // 2 - dw // 2
            dy = HEIGHT // 2 - dh // 2
            body_right = dx + 2 + dw - 4
            body_bottom = dy + 30 + dh - 32
            ok_rect = pygame.Rect(body_right - 180, body_bottom - 32, 80, 24)
            cancel_rect = pygame.Rect(body_right - 90, body_bottom - 32, 80, 24)
            if ok_rect.collidepoint(mx, my):
                _run_dialog_open = False
                _set_mobile_text_input(False)
                if _run_dialog_text.strip():
                    _os_phase = PHASE_BROWSER
                    _browser_url = _run_dialog_text.strip()
                    _navigate_to_url(_run_dialog_text.strip())
                    _run_dialog_text = ""
                    audio.play("menu_click", volume=0.4)
                else:
                    audio.play("empty_click", volume=0.2)
                return True
            if cancel_rect.collidepoint(mx, my):
                _run_dialog_open = False
                _set_mobile_text_input(False)
                _run_dialog_text = ""
                audio.play("empty_click", volume=0.2)
                return True
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_RETURN or event.key == pygame.K_KP_ENTER:
                _run_dialog_open = False
                _set_mobile_text_input(False)
                if _run_dialog_text.strip():
                    _os_phase = PHASE_BROWSER
                    _browser_url = _run_dialog_text.strip()
                    _navigate_to_url(_run_dialog_text.strip())
                    _run_dialog_text = ""
                    audio.play("menu_click", volume=0.4)
                else:
                    audio.play("empty_click", volume=0.2)
                return True
            elif event.key == pygame.K_ESCAPE:
                _run_dialog_open = False
                _set_mobile_text_input(False)
                _run_dialog_text = ""
                audio.play("empty_click", volume=0.2)
                return True
            elif event.key == pygame.K_BACKSPACE:
                _run_dialog_text = _run_dialog_text[:-1]
                audio.play("type_tick", volume=0.1)
                return True
            elif event.unicode and event.unicode.isprintable() and len(_run_dialog_text) < 40:
                _run_dialog_text += event.unicode
                audio.play("type_tick", volume=0.1)
                return True
        return True  # consume all events while the Run dialog is open

    # ── Start menu (overlays on desktop) ──
    if _os_phase == PHASE_DESKTOP and _start_menu_open:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = _canvas_pos(event.pos)
            # Start menu position (must match _draw_start_menu).
            sm_x = 4
            sm_y = HEIGHT - 36 - 280
            sm_w = 200
            sm_h = 280
            # Click outside the menu closes it.
            if not (sm_x <= mx <= sm_x + sm_w and sm_y <= my <= sm_y + sm_h):
                _start_menu_open = False
                _start_submenu = None
                audio.play("empty_click", volume=0.2)
                return True
            # Menu items.
            items = [
                ("programs", 0), ("documents", 1), ("settings", 2),
                ("find", 3), ("help", 4), ("run", 5), ("shutdown", 6),
            ]
            for item_id, idx in items:
                iy = sm_y + 8 + idx * 36
                # Sidebar width = 28 (matches _draw_start_menu). Items start
                # after the sidebar so the "IPA" banner isn't clickable.
                sidebar_w = 28
                item_rect = pygame.Rect(sm_x + sidebar_w + 4, iy, sm_w - sidebar_w - 8, 32)
                if item_rect.collidepoint(mx, my):
                    if item_id == "programs":
                        # Toggle submenu.
                        _start_submenu = "programs" if _start_submenu != "programs" else None
                        audio.play("menu_hover", volume=0.2)
                    elif item_id == "documents":
                        _start_submenu = "documents" if _start_submenu != "documents" else None
                        audio.play("menu_hover", volume=0.2)
                    elif item_id == "settings":
                        _start_menu_open = False
                        _start_submenu = None
                        _os_phase = PHASE_INFO
                        _info_content = "system"
                        _info_sub = None
                        audio.play("menu_click", volume=0.4)
                    elif item_id == "run":
                        _start_menu_open = False
                        _start_submenu = None
                        _run_dialog_open = True
                        _run_dialog_text = ""
                        _set_mobile_text_input(True)
                        audio.play("menu_click", volume=0.4)
                    elif item_id == "shutdown":
                        _start_menu_open = False
                        _start_submenu = None
                        # Shut down the OS - returns to gameplay.
                        deactivate_upload_os()
                        audio.play("menu_click", volume=0.4)
                    else:
                        # Find / Help - no action, just close.
                        _start_menu_open = False
                        _start_submenu = None
                        audio.play("empty_click", volume=0.2)
                    return True
            # Submenu clicks (Programs / Documents).
            if _start_submenu == "programs":
                sub_items = ["evidence", "acarizwork", "system", "logs"]
                sub_x = sm_x + sm_w
                for i, sid in enumerate(sub_items):
                    sy = sm_y + 8 + i * 36
                    sub_rect = pygame.Rect(sub_x + 4, sy, 180, 32)
                    if sub_rect.collidepoint(mx, my):
                        _start_menu_open = False
                        _start_submenu = None
                        if sid == "acarizwork":
                            _os_phase = PHASE_BROWSER
                            _browser_page = "home"
                        else:
                            _os_phase = PHASE_INFO
                            _info_content = sid
                            _info_sub = None
                        audio.play("menu_click", volume=0.4)
                        return True
            elif _start_submenu == "documents":
                doc_ids = ["decree", "auth_chain", "mag_packet"]
                sub_x = sm_x + sm_w
                for i, did in enumerate(doc_ids):
                    sy = sm_y + 8 + i * 36
                    sub_rect = pygame.Rect(sub_x + 4, sy, 180, 32)
                    if sub_rect.collidepoint(mx, my):
                        _start_menu_open = False
                        _start_submenu = None
                        _os_phase = PHASE_INFO
                        _info_content = "evidence"
                        _info_sub = did  # open the document viewer directly
                        audio.play("menu_click", volume=0.4)
                        return True
            return True
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            _start_menu_open = False
            _start_submenu = None
            return True
        # Mouse motion updates the hovered submenu (for cascade feel).
        if event.type == pygame.MOUSEMOTION:
            mx, my = _canvas_pos(event.pos)
            sm_x = 4
            sm_y = HEIGHT - 36 - 280
            # If hovering Programs/Documents, auto-open that submenu.
            for item_id, idx in [("programs", 0), ("documents", 1)]:
                iy = sm_y + 8 + idx * 36
                sidebar_w = 28  # match _draw_start_menu
                item_rect = pygame.Rect(sm_x + sidebar_w + 4, iy, 200 - sidebar_w - 8, 32)
                if item_rect.collidepoint(mx, my):
                    if _start_submenu != item_id:
                        _start_submenu = item_id
                    return True
        return True  # consume all events while the Start menu is open

    # ── DESKTOP: click icons + Start button ──
    if _os_phase == PHASE_DESKTOP:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return "pause"
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = _canvas_pos(event.pos)
            # Start button (bottom-left, in the taskbar).
            start_btn_rect = pygame.Rect(4, HEIGHT - 36 + 4, 80, 28)
            if start_btn_rect.collidepoint(mx, my):
                _start_menu_open = not _start_menu_open
                _start_submenu = None
                audio.play("menu_click", volume=0.4)
                return True
            # Desktop icons.
            icon_rects = _get_desktop_icon_click_rects()
            for i, icon in enumerate(DESKTOP_ICONS):
                rect = icon_rects[i]
                if rect.collidepoint(mx, my):
                    if icon["id"] == "acarizwork":
                        _os_phase = PHASE_BROWSER
                        _os_timer = 0
                        _browser_page = "home"
                        audio.play("menu_click", volume=0.4)
                    elif icon["id"] == "evidence":
                        _os_phase = PHASE_INFO
                        _info_content = "evidence"
                        _info_sub = None  # start at file manager
                        audio.play("menu_click", volume=0.4)
                    elif icon["id"] == "system":
                        _os_phase = PHASE_INFO
                        _info_content = "system"
                        _info_sub = None  # start at control panel
                        audio.play("menu_click", volume=0.4)
                    elif icon["id"] == "logs":
                        _os_phase = PHASE_INFO
                        _info_content = "logs"
                        _info_sub = None
                        audio.play("menu_click", volume=0.4)
                    return True
        return True

    # ── INFO: file manager / control panel / logs / document viewer ──
    if _os_phase == PHASE_INFO:
        # Window position (must match _draw_info).
        win_x = WIDTH // 2 - 280
        win_y = 100
        win_w, win_h = 560, 460  # bigger window for the richer content
        win_rect = pygame.Rect(win_x, win_y, win_w, win_h)
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = _canvas_pos(event.pos)
            # Click outside the window closes it.
            if not win_rect.collidepoint(mx, my):
                _os_phase = PHASE_DESKTOP
                _info_content = None
                _info_sub = None
                audio.play("menu_click", volume=0.3)
                return True
            # Close (X) button - top-right of title bar.
            close_rect = pygame.Rect(win_x + win_w - 28, win_y + 4, 22, 20)
            if close_rect.collidepoint(mx, my):
                _os_phase = PHASE_DESKTOP
                _info_content = None
                _info_sub = None
                audio.play("menu_click", volume=0.3)
                return True
            # Back button (when in a sub-view like a document or control panel sub).
            if _info_sub is not None:
                back_rect = pygame.Rect(win_x + 12, win_y + win_h - 38, 80, 28)
                if back_rect.collidepoint(mx, my):
                    _info_sub = None
                    audio.play("menu_click", volume=0.3)
                    return True
            # ── Evidence file manager: file double-click ──
            if _info_content == "evidence" and _info_sub is None:
                # File list area (right pane). The +28 offset matches the
                # column headers drawn above the file rows in
                # _draw_evidence_file_manager (NAME/SIZE/MODIFIED).
                list_x = win_x + 160
                list_y = win_y + 40
                doc_ids = ["decree", "auth_chain", "mag_packet"]
                for i, did in enumerate(doc_ids):
                    ry = list_y + 28 + i * 40  # +28 to skip the column header row
                    row_rect = pygame.Rect(list_x, ry, win_w - 170, 32)
                    if row_rect.collidepoint(mx, my):
                        now = _now_ms()
                        # Mobile opens on single tap; PC keeps 500ms double-click.
                        if _is_mobile_ui() or (_last_clicked_file == i and now - _last_click_time < 500):
                            _info_sub = did  # open the document viewer
                            audio.play("menu_click", volume=0.4)
                        else:
                            _last_clicked_file = i
                            _last_click_time = now
                            audio.play("type_tick", volume=0.15)
                        return True
            # ── System control panel: icon clicks ──
            if _info_content == "system" and _info_sub is None:
                # Grid of 5 icons (3 columns x 2 rows, last row has 2).
                # Anchored to body_rect (window body, below the title bar) -
                # must match _draw_control_panel_grid exactly.
                grid_x = win_x + 2 + 40   # body_rect.x + 40 (body_rect.x = win_x + 2)
                grid_y = win_y + 30 + 30  # body_rect.y + 30 (body_rect.y = win_y + 30)
                icon_w, icon_h = 80, 80
                gap_x, gap_y = 120, 110
                for i, item in enumerate(CONTROL_PANEL_ITEMS):
                    col = i % 3
                    row = i // 3
                    ix = grid_x + col * (icon_w + gap_x)
                    iy = grid_y + row * (icon_h + gap_y)
                    icon_rect = pygame.Rect(ix, iy, icon_w, icon_h)
                    if icon_rect.collidepoint(mx, my):
                        _info_sub = item["id"]
                        audio.play("menu_click", volume=0.4)
                        return True
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            if _info_sub is not None:
                _info_sub = None
                audio.play("menu_click", volume=0.3)
            else:
                _os_phase = PHASE_DESKTOP
                _info_content = None
                _info_sub = None
                audio.play("menu_click", volume=0.3)
            return True
        return True

    # ── BROWSER: click links/buttons + URL bar editing ──
    if _os_phase == PHASE_BROWSER:
        # ── URL bar editing (keyboard input when _url_editing is True) ──
        if _url_editing:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                mx, my = _canvas_pos(event.pos)
                win_x = WIDTH // 2 - 360
                win_y = 60
                url_rect = pygame.Rect(win_x + 2 + 178, win_y + 30 + 8, 720 - 188, 24)
                if url_rect.collidepoint(mx, my):
                    return True
                _url_editing = False
                _set_mobile_text_input(False)
                _browser_url = BROWSER_PAGES.get(_browser_page, {}).get("url", "acarizwork.net")
                # Fall through so the tap outside the URL bar activates its target.
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_RETURN or event.key == pygame.K_KP_ENTER:
                    # Navigate to the typed URL.
                    _url_editing = False
                    _set_mobile_text_input(False)
                    _navigate_to_url(_browser_url)
                    audio.play("menu_click", volume=0.4)
                    return True
                elif event.key == pygame.K_ESCAPE:
                    _url_editing = False
                    _set_mobile_text_input(False)
                    _browser_url = BROWSER_PAGES.get(_browser_page, {}).get("url", "acarizwork.net")
                    audio.play("empty_click", volume=0.2)
                    return True
                elif event.key == pygame.K_BACKSPACE:
                    _browser_url = _browser_url[:-1]
                    audio.play("type_tick", volume=0.1)
                    return True
                elif event.unicode and event.unicode.isprintable() and len(_browser_url) < 40:
                    _browser_url += event.unicode
                    audio.play("type_tick", volume=0.1)
                    return True
            if _url_editing:
                return True  # consume remaining non-outside-click events while editing

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = _canvas_pos(event.pos)
            win_x = WIDTH // 2 - 360
            win_y = 60
            body_x = win_x + 2
            body_y = win_y + 30
            tb_y = body_y + 8
            page_y = tb_y + 32
            # ── URL bar click → start editing ──
            url_rect = pygame.Rect(body_x + 178, tb_y, 720 - 188, 24)
            if url_rect.collidepoint(mx, my):
                _url_editing = True
                _set_mobile_text_input(True)
                audio.play("type_tick", volume=0.15)
                return True
            # ── Toolbar buttons: Back / Forward / Home ──
            back_rect = pygame.Rect(body_x + 10, tb_y, 50, 24)
            fwd_rect = pygame.Rect(body_x + 66, tb_y, 50, 24)
            home_rect = pygame.Rect(body_x + 122, tb_y, 50, 24)
            if back_rect.collidepoint(mx, my):
                if _browser_page != "home":
                    _browser_page = "home"
                    _browser_url = "acarizwork.net"
                    audio.play("menu_click", volume=0.3)
                else:
                    audio.play("empty_click", volume=0.2)
                return True
            if fwd_rect.collidepoint(mx, my):
                audio.play("empty_click", volume=0.2)
                return True
            if home_rect.collidepoint(mx, my):
                if _browser_page != "home":
                    _browser_page = "home"
                    _browser_url = "acarizwork.net"
                    audio.play("menu_click", volume=0.3)
                else:
                    audio.play("empty_click", volume=0.2)
                return True
            # ── Page-specific action buttons + site links ──
            if _browser_page == "home":
                # "Visit Upload Portal" button.
                page_cx = body_x + 8 + (720 - 4 - 16) // 2
                link_rect = pygame.Rect(page_cx - 120, page_y + 240, 240, 32)
                if link_rect.collidepoint(mx, my):
                    _browser_page = "upload"
                    _browser_url = "acarizwork.net/upload"
                    audio.play("menu_click", volume=0.4)
                    return True
                # Site links (clickable text lines for news/weather/forum).
                sites = [
                    ("news", "acarizwork.net/news", page_y + 142),
                    ("weather", "acarizwork.net/weather", page_y + 164),
                    ("upload", "acarizwork.net/upload", page_y + 186),
                    ("forum", "acarizwork.net/forum", page_y + 208),
                ]
                for page_id, url, sy in sites:
                    site_rect = pygame.Rect(body_x + 36, sy - 2, 700 - 72, 20)
                    if site_rect.collidepoint(mx, my):
                        _browser_page = page_id
                        _browser_url = url
                        audio.play("menu_click", volume=0.3)
                        return True
            elif _browser_page == "upload":
                page_cx = body_x + 8 + (720 - 4 - 16) // 2
                attach_rect = pygame.Rect(page_cx - 80, page_y + 180, 160, 34)
                if attach_rect.collidepoint(mx, my):
                    _os_phase = PHASE_FILE_PICKER
                    _os_timer = 0
                    audio.play("menu_click", volume=0.4)
                    return True
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            _os_phase = PHASE_DESKTOP
            audio.play("menu_click", volume=0.3)
            return True
        return True

    # ── FILE PICKER: select files, then UPLOAD ──
    if _os_phase == PHASE_FILE_PICKER:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = _canvas_pos(event.pos)
            # File picker window position (must match _draw_file_picker).
            win_x = WIDTH // 2 - 340
            win_y = 60
            body_x = win_x + 2
            body_y = win_y + 30
            body_w = 680 - 4
            # Check file row clicks.
            for i in range(len(EVIDENCE_FILES)):
                row_y = body_y + 40 + i * 40
                row_rect = pygame.Rect(body_x + 12, row_y, body_w - 24, 32)
                if row_rect.collidepoint(mx, my):
                    if i in _file_picker_selected:
                        _file_picker_selected.discard(i)
                    else:
                        _file_picker_selected.add(i)
                    audio.play("type_tick", volume=0.2)
                    return True
            # "UPLOAD" button - only enabled when all 3 files selected.
            upload_btn_rect = pygame.Rect(body_x + body_w // 2 - 60, body_y + (440 - 32) - 38, 120, 28)
            if upload_btn_rect.collidepoint(mx, my):
                if len(_file_picker_selected) == 3:
                    _os_phase = PHASE_UPLOAD
                    _os_timer = 0
                    _upload_progress = 0.0
                    _upload_status_idx = 0
                    audio.play("menu_click", volume=0.5)
                    return True
                else:
                    audio.play("empty_click", volume=0.3)
                    return True
            # "BACK" button.
            back_btn_rect = pygame.Rect(body_x + 12, body_y + (440 - 32) - 38, 80, 28)
            if back_btn_rect.collidepoint(mx, my):
                _os_phase = PHASE_BROWSER
                _os_timer = 0
                audio.play("menu_click", volume=0.3)
                return True
        # ESC also backs out to the browser.
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            _os_phase = PHASE_BROWSER
            _os_timer = 0
            audio.play("menu_click", volume=0.3)
            return True
        return True

    # ── UPLOAD: no input (auto-progress) ──
    if _os_phase == PHASE_UPLOAD:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return "pause"
        return True

    # ── DONE: any key/click to continue (after minimum hold) ──
    if _os_phase == PHASE_DONE:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return "pause"
        # After a short minimum hold (so the player can read the success
        # message), any click or keypress force-completes the upload and
        # hands off to gameplay. Without this the "[CLICK] to continue"
        # hint was a lie - clicks were silently swallowed and the player
        # had to wait the full 3-second timer.
        if _done_timer > 60:
            if event.type == pygame.KEYDOWN or (
                event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
            ):
                # Force the done timer past the auto-handoff threshold so
                # is_upload_complete() returns True on the next frame.
                _done_timer = 240
                audio.play("menu_click", volume=0.4)
                return True
        return True

    return True


def _get_desktop_icon_rects():
    """Return draw rects for the 4 desktop icons.

    Layout: 2x2 grid in the upper-left corner. The previous vertical stack
    reached y≈450 and overlapped the IPA wallpaper logo (centered at
    HEIGHT/2-40 with radius 80, so spanning y=230..390). A 2x2 grid keeps
    every icon well clear of the logo.
    """
    rects = []
    icon_w, icon_h = 72, 72
    start_x = 30
    start_y = 50
    gap_x, gap_y = 24, 96  # extra vertical gap for the label
    for i in range(4):
        col = i % 2
        row = i // 2
        x = start_x + col * (icon_w + gap_x)
        y = start_y + row * (icon_h + gap_y)
        rects.append(pygame.Rect(x, y, icon_w, icon_h))
    return rects


def _get_desktop_icon_click_rects():
    """Return click rects INCLUDING the label area (for hover/click detection).

    Must mirror the layout returned by _get_desktop_icon_rects (2x2 grid).
    """
    rects = []
    icon_w, icon_h = 72, 72
    start_x = 30
    start_y = 50
    gap_x, gap_y = 24, 96
    for i in range(4):
        col = i % 2
        row = i // 2
        x = start_x + col * (icon_w + gap_x)
        y = start_y + row * (icon_h + gap_y)
        rects.append(pygame.Rect(x - 4, y - 4, icon_w + 8, icon_h + 24))
    return rects


def _draw_rounded_rect(surface, color, rect, radius=6, width=0):
    """Draw a rounded rectangle - Win XP style."""
    pygame.draw.rect(surface, color, rect, width, border_radius=radius)


def _draw_xp_button(surface, rect, text, font, hovered=False, enabled=True, color=None):
    """Draw a Win XP-style button: rounded, gradient, beveled."""
    if not enabled:
        bg = CRT_DARK; border = CRT_DARK; text_col = CRT_DARK
    elif hovered:
        bg = (15, 60, 30); border = CRT_BRIGHT; text_col = CRT_BRIGHT
    else:
        bg = (8, 35, 18); border = CRT_GREEN; text_col = CRT_GREEN if color is None else color
    _draw_rounded_rect(surface, bg, rect, radius=4)
    _draw_rounded_rect(surface, border, rect, radius=4, width=1)
    txt = font.render(text, True, text_col)
    surface.blit(txt, (rect.centerx - txt.get_width() // 2, rect.centery - txt.get_height() // 2))


def _draw_xp_title_bar(surface, rect, title_text, font, active=True):
    """Draw a Win XP-style window title bar (green-phosphor)."""
    tb_h = 28
    for i in range(tb_h):
        t = i / tb_h
        r = int(CRT_DARK[0] + (CRT_GREEN[0] - CRT_DARK[0]) * t * 0.6)
        g = int(CRT_DARK[1] + (CRT_GREEN[1] - CRT_DARK[1]) * t * 0.6)
        b = int(CRT_DARK[2] + (CRT_GREEN[2] - CRT_DARK[2]) * t * 0.6)
        pygame.draw.line(surface, (r, g, b), (rect.x + 2, rect.y + i), (rect.right - 2, rect.y + i))
    for corner in [(rect.x, rect.y), (rect.right - 1, rect.y)]:
        pygame.draw.circle(surface, CRT_BG, corner, 4)
    title = font.render(title_text, True, CRT_BRIGHT if active else CRT_DIM_GREEN)
    surface.blit(title, (rect.x + 10, rect.y + 6))
    btn_w, btn_h = 18, 16
    btn_y = rect.y + 6
    for bx_offset, symbol in [(rect.right - 70, "_"), (rect.right - 48, "[]"), (rect.right - 26, "X")]:
        btn_rect = pygame.Rect(bx_offset, btn_y, btn_w, btn_h)
        pygame.draw.rect(surface, (8, 35, 18), btn_rect, border_radius=2)
        pygame.draw.rect(surface, CRT_GREEN, btn_rect, 1, border_radius=2)
        sym = font.render(symbol, True, CRT_GREEN)
        surface.blit(sym, (btn_rect.centerx - sym.get_width() // 2, btn_rect.centery - sym.get_height() // 2))


def _draw_xp_window(surface, rect, title_text, font, font_small):
    """Draw a full Win XP-style window: title bar + body + border."""
    shadow = pygame.Surface((rect.w + 8, rect.h + 8), pygame.SRCALPHA)
    pygame.draw.rect(shadow, (0, 30, 15, 100), shadow.get_rect(), border_radius=8)
    surface.blit(shadow, (rect.x - 2, rect.y + 4))
    _draw_rounded_rect(surface, CRT_BG, rect, radius=6)
    _draw_rounded_rect(surface, CRT_GREEN, rect, radius=6, width=2)
    _draw_xp_title_bar(surface, rect, title_text, font_small)
    body_rect = pygame.Rect(rect.x + 2, rect.y + 30, rect.w - 4, rect.h - 32)
    pygame.draw.rect(surface, CRT_BG, body_rect)
    pygame.draw.line(surface, CRT_DIM_GREEN, (body_rect.x, body_rect.y), (body_rect.right, body_rect.y), 1)
    return body_rect


def _draw_ipa_wallpaper(surface):
    """Draw the IPA propaganda wallpaper (green-phosphor on black)."""
    for i in range(-HEIGHT, WIDTH, 40):
        pygame.draw.line(surface, (3, 15, 8), (i, 0), (i + HEIGHT, HEIGHT), 1)
    logo_cx = WIDTH - 200
    logo_cy = HEIGHT // 2 - 40
    logo_r = 80
    shield_pts = [
        (logo_cx - logo_r, logo_cy - logo_r), (logo_cx + logo_r, logo_cy - logo_r),
        (logo_cx + logo_r, logo_cy + logo_r // 2), (logo_cx, logo_cy + logo_r),
        (logo_cx - logo_r, logo_cy + logo_r // 2),
    ]
    pygame.draw.polygon(surface, (5, 25, 12), shield_pts)
    pygame.draw.polygon(surface, (10, 40, 20), shield_pts, 2)
    star_pts = []
    for i in range(10):
        angle = i * math.pi / 5 - math.pi / 2
        r = logo_r * 0.5 if i % 2 == 0 else logo_r * 0.22
        star_pts.append((logo_cx + math.cos(angle) * r, logo_cy + math.sin(angle) * r))
    pygame.draw.polygon(surface, (8, 35, 18), star_pts)
    pygame.draw.polygon(surface, (15, 50, 25), star_pts, 1)
    ipa_font = _font("Arial Black", 28, bold=True)
    ipa_text = ipa_font.render(_T("os.ipa"), True, (15, 55, 28))
    surface.blit(ipa_text, (logo_cx - ipa_text.get_width() // 2, logo_cy - ipa_text.get_height() // 2))
    slogan_font = _font("Arial", 13, bold=True)
    slogan = slogan_font.render(_T("os.security_through_vigilance"), True, (8, 35, 18))
    surface.blit(slogan, (WIDTH // 2 - slogan.get_width() // 2, HEIGHT - 50))
    sub_font = _font("Arial", 10)
    sub = sub_font.render(_T("os.state_computing_division_acarist"), True, (5, 25, 12))
    surface.blit(sub, (WIDTH // 2 - sub.get_width() // 2, HEIGHT - 32))


def _draw_taskbar(surface, font_small):
    """Draw the Win XP-style taskbar (green-phosphor) at the bottom."""
    tb_y = HEIGHT - 36
    tb_h = 36
    for i in range(tb_h):
        t = i / tb_h
        r = int(4 + 8 * t); g = int(20 + 25 * t); b = int(10 + 12 * t)
        pygame.draw.line(surface, (r, g, b), (0, tb_y + i), (WIDTH, tb_y + i))
    pygame.draw.line(surface, CRT_DIM_GREEN, (0, tb_y), (WIDTH, tb_y), 1)
    # Start button.
    start_rect = pygame.Rect(4, tb_y + 4, 80, 28)
    mouse_pos = get_scaled_mouse()
    start_hovered = start_rect.collidepoint(mouse_pos)
    start_bg = (15, 60, 30) if start_hovered else (8, 40, 20)
    _draw_rounded_rect(surface, start_bg, start_rect, radius=4)
    _draw_rounded_rect(surface, CRT_BRIGHT if start_hovered else CRT_GREEN, start_rect, radius=4, width=1)
    flag_x = start_rect.x + 12; flag_y = start_rect.centery
    pygame.draw.polygon(surface, CRT_BRIGHT, [
        (flag_x, flag_y - 7), (flag_x + 8, flag_y - 4),
        (flag_x + 8, flag_y + 4), (flag_x, flag_y + 7),
    ])
    start_text = font_small.render(_T("os.start"), True, CRT_BRIGHT)
    surface.blit(start_text, (flag_x + 14, start_rect.centery - start_text.get_height() // 2))
    # Task button for open app.
    if _os_phase in (PHASE_BROWSER, PHASE_FILE_PICKER, PHASE_UPLOAD):
        task_label = "Acarizwork Browser" if _os_phase == PHASE_BROWSER else \
                     "File Picker" if _os_phase == PHASE_FILE_PICKER else "Uploading..."
        task_rect = pygame.Rect(92, tb_y + 4, 160, 28)
        _draw_rounded_rect(surface, (10, 45, 22), task_rect, radius=3)
        _draw_rounded_rect(surface, CRT_GREEN, task_rect, radius=3, width=1)
        task_text = font_small.render(task_label, True, CRT_BRIGHT)
        surface.blit(task_text, (task_rect.x + 8, task_rect.centery - task_text.get_height() // 2))
    # Clock.
    clock_text = font_small.render(_T("os.03_47"), True, CRT_DIM_GREEN)
    surface.blit(clock_text, (WIDTH - clock_text.get_width() - 12, tb_y + 10))


def draw_upload_os(surface):
    """Draw the upload OS on the given surface."""
    if not _os_active:
        return

    # ── CRT background ──
    surface.fill(CRT_BG)

    # ── Scanlines (every 3px) ──
    for y in range(0, HEIGHT, 3):
        pygame.draw.line(surface, (0, 30, 15), (0, y), (WIDTH, y), 1)

    # ── CRT flicker (subtle, random) ──
    if _rng_legacy.random() < 0.08:
        flicker = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        flicker.fill((30, 80, 40, 12))
        surface.blit(flicker, (0, 0))

    # ── Radial CRT vignette (darker corners, bright center) ──
    _draw_radial_vignette(surface)

    # ── Phase-specific rendering ──
    if _os_phase == PHASE_BOOT:
        _draw_boot(surface)
    elif _os_phase == PHASE_LOGIN:
        _draw_login(surface)
    elif _os_phase == PHASE_ARM:
        _draw_arm(surface)
    elif _os_phase == PHASE_DESKTOP:
        _draw_desktop(surface)
    elif _os_phase == PHASE_BROWSER:
        _draw_browser(surface)
    elif _os_phase == PHASE_FILE_PICKER:
        _draw_file_picker(surface)
    elif _os_phase == PHASE_UPLOAD:
        _draw_upload(surface)
    elif _os_phase == PHASE_DONE:
        _draw_done(surface)
    elif _os_phase == PHASE_INFO:
        _draw_info(surface)

    # ── Custom cursor (drawn last, on top of everything) ──
    _draw_custom_cursor(surface)


def _draw_boot(surface):
    """Phase 1: BIOS POST + IPA OS boot screen.

    The CRT warm-up is a 3-stage effect that mimics a real CRT powering on:
      Frames  0–14: Green flash fades IN (CRT tube charges up)
      Frames 15–29: Green flash fades OUT, revealing boot text underneath
      Frame  30+:   Boot text only, no flash
    Previously the warm-up faded IN to full opaque green then hard-cut to
    black - that read as a glitch, not a power-on.
    """
    # ── CRT warm-up flash overlay ──
    # Fade in (0–14) then fade out (15–29). The boot text is drawn
    # underneath the flash, so as the flash fades out the text "appears"
    # through it - like a real CRT warming up.
    if _os_timer < 30:
        if _os_timer < 15:
            # Fade in: alpha 0 → 220 (not full 255 - a real CRT flash
            # isn't perfectly opaque, you can still see scanlines through it).
            flash_alpha = int(220 * (_os_timer / 15))
        else:
            # Fade out: alpha 220 → 0 over 15 frames.
            flash_alpha = int(220 * (1 - (_os_timer - 15) / 15))
        if flash_alpha > 0:
            flash = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            flash.fill((CRT_GREEN[0], CRT_GREEN[1], CRT_GREEN[2], flash_alpha))
            surface.blit(flash, (0, 0))

    # ── Boot lines (typed out progressively, with phosphor afterglow) ──
    # Drawn underneath the warm-up flash, so they're hidden while the flash
    # is opaque and revealed as it fades.
    # Each line starts bright (PHOS_BRIGHT) when it first appears, then
    # fades to its normal color over ~10 frames - mimics phosphor decay.
    font = _font("Consolas", 16)
    y = 60
    for i in range(_boot_lines_shown):
        line = _boot_lines()[i]
        base_color = CRT_BRIGHT if "IPA OS" in line else CRT_GREEN
        if "class-3 offense" in line:
            base_color = CRT_AMBER
        age = _boot_line_ages.get(i, 999)
        if age < 10:
            # Fresh line - blend from PHOS_BRIGHT to base_color.
            t = age / 10.0
            color = tuple(int(CRT_BRIGHT[j] * (1 - t) + base_color[j] * t) for j in range(3))
        else:
            color = base_color
        txt = font.render(line, True, color)
        surface.blit(txt, (60, y))
        y += 22

    # Blinking cursor at the end.
    if _boot_lines_shown < len(_boot_lines()) and (_os_timer % 24) < 12:
        cursor_y = 60 + _boot_lines_shown * 22
        pygame.draw.rect(surface, CRT_GREEN, (60, cursor_y + 2, 10, 16))

    # Skip hint at the bottom (appears after the warm-up finishes).
    if _os_timer > 30:
        skip_font = _font("Consolas", 13)
        skip_txt = skip_font.render(_T("os.space_skip"), True, CRT_DIM_GREEN)
        surface.blit(skip_txt, (WIDTH - skip_txt.get_width() - 20, HEIGHT - 30))


def _draw_login(surface):
    """Phase 2: Login screen with username + password."""
    font_big = _font("Consolas", 28, bold=True)
    font = _font("Consolas", 18)
    font_small = _font("Consolas", 14)

    # Title (with chromatic aberration - it's the brightest text on screen).
    _draw_chromatic_text(surface, font_big, "IPA OS v3.7.2 - LOGIN",
                         (WIDTH // 2 - font_big.size("IPA OS v3.7.2 - LOGIN")[0] // 2, 120),
                         CRT_BRIGHT, offset=1)

    # Subtitle.
    sub = font.render(_T("os.state_computing_division_authori"), True, CRT_DIM_GREEN)
    surface.blit(sub, (WIDTH // 2 - sub.get_width() // 2, 160))

    # Username field (pre-filled).
    user_label = font.render(_T("os.username"), True, CRT_GREEN)
    surface.blit(user_label, (WIDTH // 2 - 150, 240))
    user_value = font.render(_T("os.operator"), True, CRT_BRIGHT)
    surface.blit(user_value, (WIDTH // 2 - 150, 270))
    pygame.draw.line(surface, CRT_DIM_GREEN,
                     (WIDTH // 2 - 150, 295), (WIDTH // 2 + 150, 295), 1)

    # Password field.
    pass_label = font.render(_prof("PASSWORD:", "STATION KEY:"), True, CRT_GREEN)
    surface.blit(pass_label, (WIDTH // 2 - 150, 330))
    # M2 masks a typed password; M3 shows the key already on the pad.
    masked = _login_password if _os_profile == PROFILE_M3 else "*" * len(_login_password)
    pass_value = font.render(masked, True, CRT_BRIGHT)
    surface.blit(pass_value, (WIDTH // 2 - 150, 360))
    pygame.draw.line(surface, CRT_DIM_GREEN,
                     (WIDTH // 2 - 150, 385), (WIDTH // 2 + 150, 385), 1)

    # Blinking cursor on password.
    if (_os_timer % 24) < 12:
        cursor_x = WIDTH // 2 - 150 + pass_value.get_width() + 2
        pygame.draw.rect(surface, CRT_GREEN, (cursor_x, 362, 10, 20))

    # Error message (or lockout countdown).
    if _login_lockout_timer > 0:
        secs = _login_lockout_timer // 60 + 1
        lock_msg = font.render(_T("os.account_locked_secs_s", secs=secs), True, CRT_RED)
        # Pulsing effect.
        if (_os_timer % 30) < 15:
            lock_msg = font.render(_T("os.account_locked_secs_s", secs=secs), True, (255, 120, 120))
        surface.blit(lock_msg, (WIDTH // 2 - lock_msg.get_width() // 2, 420))
        # Sub-message.
        sub_lock = font_small.render(_T("os.too_many_failed_attempts_wait_or"), True, CRT_DIM_GREEN)
        surface.blit(sub_lock, (WIDTH // 2 - sub_lock.get_width() // 2, 448))
    elif _login_error:
        err = font.render(_login_error, True, CRT_RED)
        surface.blit(err, (WIDTH // 2 - err.get_width() // 2, 420))

    # Hint (sticky note style). The box is sized to its longest line: the
    # caption is ~350px, so the old hard 280px box let it spill out both
    # sides.
    note_title = _prof("[ STICKY NOTE ]", "[ STATION KEY ]")
    note_l1 = _prof("Default admin password: admin",
                    "Station key: VOSTRAL (pre-filled)")
    note_l2 = _prof("(reset by IT last quarter - never changed)",
                    "(Volkov left it here years ago)")
    t_surf = font_small.render(note_title, True, (200, 200, 150))
    t1 = font_small.render(note_l1, True, (220, 220, 180))
    t2 = font_small.render(note_l2, True, (180, 180, 140))
    note_w = max(t_surf.get_width(), t1.get_width(), t2.get_width()) + 28
    note_h = 58
    note_x = WIDTH // 2 - note_w // 2
    hint_box = pygame.Surface((note_w, note_h), pygame.SRCALPHA)
    hint_box.fill((80, 80, 60, 200))
    pygame.draw.rect(hint_box, (140, 140, 100), hint_box.get_rect(), 1)
    surface.blit(hint_box, (note_x, 470))
    surface.blit(t_surf, (WIDTH // 2 - t_surf.get_width() // 2, 478))
    surface.blit(t1, (WIDTH // 2 - t1.get_width() // 2, 498))
    surface.blit(t2, (WIDTH // 2 - t2.get_width() // 2, 514))

    # Enter hint.
    enter_txt = "[TAP SCREEN] LOGIN" if _is_mobile_ui() else _T("os.enter_login")
    enter_hint = font.render(enter_txt, True, CRT_BRIGHT if _is_mobile_ui() else CRT_DIM_GREEN)
    surface.blit(enter_hint, (WIDTH // 2 - enter_hint.get_width() // 2, 580))


def _live_address_clock():
    """Real 22:00 clock left in the slice, or None outside Mission 3."""
    try:
        from core.state import STATE
        left = getattr(STATE, "m3_bcast_time_left", None)
        if left is None:
            return None
        total = max(0, int(left) // 60)
        return "%02d:%02d" % (total // 60, total % 60)
    except Exception:
        return None


def _draw_arm(surface):
    """M3 only: arm the studio transmitter before the desktop opens.

    Mission 2's upload starts at a desktop with no ceremony. Going live on a
    state address is the whole point of this slice, so the M3 run opens with
    an explicit, losable hold: release the key and the bar bleeds back down.
    """
    font_big = _font("Consolas", 26, bold=True)
    font = _font("Consolas", 17)
    font_small = _font("Consolas", 13)

    title = "ARM THE STUDIO UPLINK"
    t = font_big.render(title, True, CRT_BRIGHT)
    _draw_chromatic_text(surface, font_big, title,
                         (WIDTH // 2 - t.get_width() // 2, 150), CRT_BRIGHT, offset=1)

    sub = font.render(_T("os.address_slot_22_00_is_engaged_pr"),
                      True, CRT_AMBER)
    surface.blit(sub, (WIDTH // 2 - sub.get_width() // 2, 192))
    sub2 = font.render(_T("os.override_locally_then_seize_the"),
                       True, CRT_DIM_GREEN)
    surface.blit(sub2, (WIDTH // 2 - sub2.get_width() // 2, 214))

    clock = _live_address_clock()
    if clock is not None:
        c = font.render("ADDRESS IN %s" % clock, True, CRT_AMBER)
        surface.blit(c, (WIDTH // 2 - c.get_width() // 2, 252))

    # Hold bar.
    bar_w, bar_h = 460, 22
    bx, by = WIDTH // 2 - bar_w // 2, 320
    pygame.draw.rect(surface, CRT_BG, (bx, by, bar_w, bar_h))
    pygame.draw.rect(surface, CRT_DIM_GREEN, (bx, by, bar_w, bar_h), 1)
    fill = int(bar_w * _arm_progress)
    if fill > 0:
        col = CRT_GREEN if not _arm_lost else CRT_AMBER
        pygame.draw.rect(surface, col, (bx, by, fill, bar_h))
    for seg in range(1, 10):
        sx = bx + int(bar_w * seg / 10.0)
        pygame.draw.line(surface, CRT_DARK, (sx, by + 2), (sx, by + bar_h - 2), 1)
    pct = font_small.render("%d%%" % int(_arm_progress * 100), True, CRT_BRIGHT)
    surface.blit(pct, (WIDTH // 2 - pct.get_width() // 2, by + bar_h + 10))

    prompt = "[HOLD SCREEN]  ARM" if _is_mobile_ui() else "[HOLD SPACE]  ARM"
    p = font.render(prompt, True, CRT_BRIGHT if _arm_holding else CRT_DIM_GREEN)
    surface.blit(p, (WIDTH // 2 - p.get_width() // 2, 400))
    warn = font_small.render(_T("os.release_and_the_arm_bleeds_back"),
                             True, CRT_DIM_GREEN)
    surface.blit(warn, (WIDTH // 2 - warn.get_width() // 2, 430))

    if _arm_progress >= 1.0:
        done = font.render(_T("os.uplink_armed_terminal_ready"), True, CRT_BRIGHT)
        surface.blit(done, (WIDTH // 2 - done.get_width() // 2, 470))


def _draw_desktop(surface):
    """Phase 3: Win XP-style desktop (green-phosphor) with taskbar + icons."""
    font = _font("Arial", 13, bold=True)
    font_small = _font("Arial", 11)
    _draw_ipa_wallpaper(surface)
    mouse_pos = get_scaled_mouse()
    icon_rects = _get_desktop_icon_click_rects()
    icon_draw_rects = _get_desktop_icon_rects()
    for i, icon in enumerate(DESKTOP_ICONS):
        draw_rect = icon_draw_rects[i]
        click_rect = icon_rects[i]
        hovered = click_rect.collidepoint(mouse_pos)
        if hovered:
            bg = pygame.Surface((click_rect.w, click_rect.h), pygame.SRCALPHA)
            bg.fill((20, 80, 40, 80))
            surface.blit(bg, (click_rect.x, click_rect.y))
            pygame.draw.rect(surface, CRT_DIM_GREEN, click_rect, 1)
        gx, gy = draw_rect.centerx, draw_rect.centery
        if icon["id"] == "evidence":
            for j in range(3):
                fx = gx - 18 + j * 3; fy = gy - 18 + j * 3
                pygame.draw.rect(surface, (10, 45, 22), (fx, fy, 32, 36), border_radius=2)
                pygame.draw.rect(surface, CRT_GREEN, (fx, fy, 32, 36), 1, border_radius=2)
                pygame.draw.line(surface, CRT_GREEN, (fx + 5, fy + 10), (fx + 27, fy + 10), 1)
                pygame.draw.line(surface, CRT_GREEN, (fx + 5, fy + 16), (fx + 27, fy + 16), 1)
                pygame.draw.line(surface, CRT_GREEN, (fx + 5, fy + 22), (fx + 22, fy + 22), 1)
        elif icon["id"] == "acarizwork":
            pygame.draw.circle(surface, (5, 30, 15), (gx, gy), 22)
            pygame.draw.circle(surface, CRT_GREEN, (gx, gy), 22, 2)
            pygame.draw.ellipse(surface, CRT_GREEN, (gx - 22, gy - 10, 44, 20), 1)
            pygame.draw.ellipse(surface, CRT_GREEN, (gx - 22, gy - 18, 44, 36), 1)
            pygame.draw.line(surface, CRT_GREEN, (gx - 22, gy), (gx + 22, gy), 1)
            pygame.draw.line(surface, CRT_GREEN, (gx, gy - 22), (gx, gy + 22), 1)
        elif icon["id"] == "system":
            pygame.draw.rect(surface, (8, 35, 18), (gx - 20, gy - 16, 40, 28), border_radius=3)
            pygame.draw.rect(surface, CRT_GREEN, (gx - 20, gy - 16, 40, 28), 2, border_radius=3)
            pygame.draw.rect(surface, (5, 25, 12), (gx - 16, gy - 12, 32, 20))
            pygame.draw.rect(surface, CRT_DIM_GREEN, (gx - 7, gy + 12, 14, 4), border_radius=1)
            pygame.draw.rect(surface, CRT_DIM_GREEN, (gx - 12, gy + 16, 24, 3), border_radius=1)
        elif icon["id"] == "logs":
            pygame.draw.rect(surface, (8, 35, 18), (gx - 18, gy - 20, 36, 40), border_radius=2)
            pygame.draw.rect(surface, CRT_GREEN, (gx - 18, gy - 20, 36, 40), 1, border_radius=2)
            for j in range(4):
                ly = gy - 12 + j * 8
                pygame.draw.line(surface, CRT_GREEN, (gx - 12, ly), (gx + 12, ly), 1)
        label_color = CRT_BRIGHT if hovered else CRT_GREEN
        label = font.render(icon["label"], True, label_color)
        shadow = font.render(icon["label"], True, (0, 0, 0))
        surface.blit(shadow, (draw_rect.centerx - shadow.get_width() // 2 + 1, draw_rect.bottom + 1))
        surface.blit(label, (draw_rect.centerx - label.get_width() // 2, draw_rect.bottom))
    _draw_taskbar(surface, font_small)
    # Start menu (drawn on top of the desktop when open).
    if _start_menu_open:
        _draw_start_menu(surface, font, font_small)
    # Run dialog (drawn on top of everything when open).
    if _run_dialog_open:
        _draw_run_dialog(surface, font, font_small)


def _draw_start_menu(surface, font, font_small):
    """Classic Win-95 style Start menu with cascading submenus."""
    mouse_pos = get_scaled_mouse()
    sm_x = 4
    sm_y = HEIGHT - 36 - 280
    sm_w = 200
    sm_h = 280
    # Menu background.
    _draw_rounded_rect(surface, (8, 35, 18), (sm_x, sm_y, sm_w, sm_h), radius=4)
    _draw_rounded_rect(surface, CRT_GREEN, (sm_x, sm_y, sm_w, sm_h), radius=4, width=1)
    # Left sidebar (IPA banner).
    sidebar_w = 28
    _draw_rounded_rect(surface, (15, 55, 28), (sm_x + 2, sm_y + 2, sidebar_w, sm_h - 4), radius=3)
    # Vertical "IPA OS" text.
    sidebar_font = _font("Arial Black", 14, bold=True)
    sb_text = sidebar_font.render(_T("os.ipa"), True, CRT_BRIGHT)
    sb_rot = pygame.transform.rotate(sb_text, 90)
    surface.blit(sb_rot, (sm_x + 8, sm_y + sm_h // 2 - sb_rot.get_height() // 2))
    # Menu items.
    items = [
        ("programs", "Programs", "»"),
        ("documents", "Documents", "»"),
        ("settings", "Settings", ""),
        ("find", "Find", ""),
        ("help", "Help", ""),
        ("run", "Run...", ""),
        ("shutdown", "Shut Down...", ""),
    ]
    for i, (item_id, label, arrow) in enumerate(items):
        iy = sm_y + 8 + i * 36
        item_rect = pygame.Rect(sm_x + sidebar_w + 4, iy, sm_w - sidebar_w - 8, 32)
        hovered = item_rect.collidepoint(mouse_pos)
        if hovered:
            _draw_rounded_rect(surface, (15, 60, 30), item_rect, radius=2)
        # Label.
        lbl_col = CRT_BRIGHT if hovered else CRT_GREEN
        lbl = font.render(label, True, lbl_col)
        surface.blit(lbl, (item_rect.x + 8, item_rect.centery - lbl.get_height() // 2))
        # Arrow (for items with submenus).
        if arrow:
            ar = font.render(arrow, True, lbl_col)
            surface.blit(ar, (item_rect.right - 16, item_rect.centery - ar.get_height() // 2))
    # Submenu (Programs or Documents).
    if _start_submenu:
        sub_items = []
        if _start_submenu == "programs":
            sub_items = [
                ("Evidence", "evidence"),
                ("Acarizwork", "acarizwork"),
                ("System", "system"),
                ("Logs", "logs"),
            ]
        elif _start_submenu == "documents":
            sub_items = [
                ("decree_47.txt", "decree"),
                ("auth_chain.log", "auth_chain"),
                ("mag_packet.draft", "mag_packet"),
            ]
        sub_x = sm_x + sm_w
        sub_w = 180
        sub_h = len(sub_items) * 36 + 16
        _draw_rounded_rect(surface, (8, 35, 18), (sub_x, sm_y, sub_w, sub_h), radius=4)
        _draw_rounded_rect(surface, CRT_GREEN, (sub_x, sm_y, sub_w, sub_h), radius=4, width=1)
        for i, (label, sid) in enumerate(sub_items):
            iy = sm_y + 8 + i * 36
            item_rect = pygame.Rect(sub_x + 4, iy, sub_w - 8, 32)
            hovered = item_rect.collidepoint(mouse_pos)
            if hovered:
                _draw_rounded_rect(surface, (15, 60, 30), item_rect, radius=2)
            lbl_col = CRT_BRIGHT if hovered else CRT_GREEN
            lbl = font.render(label, True, lbl_col)
            surface.blit(lbl, (item_rect.x + 12, item_rect.centery - lbl.get_height() // 2))


def _draw_run_dialog(surface, font, font_small):
    """Run dialog - text input for typing a URL."""
    dw, dh = 420, 140
    dx = WIDTH // 2 - dw // 2
    dy = HEIGHT // 2 - dh // 2
    # Dim background.
    dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    dim.fill((0, 0, 0, 120))
    surface.blit(dim, (0, 0))
    # Dialog window.
    win_rect = pygame.Rect(dx, dy, dw, dh)
    _draw_xp_window(surface, win_rect, "Run", font, font_small)
    body_rect = pygame.Rect(dx + 2, dy + 30, dw - 4, dh - 32)
    # Prompt.
    surface.blit(font.render(_T("os.type_the_address_of_a_website"), True, CRT_GREEN),
                 (body_rect.x + 12, body_rect.y + 8))
    # Text field.
    field_rect = pygame.Rect(body_rect.x + 12, body_rect.y + 32, body_rect.w - 24, 24)
    _draw_rounded_rect(surface, (2, 15, 8), field_rect, radius=3)
    _draw_rounded_rect(surface, CRT_BRIGHT, field_rect, radius=3, width=1)
    field_text = font_small.render(_run_dialog_text, True, CRT_BRIGHT)
    surface.blit(field_text, (field_rect.x + 4, field_rect.centery - field_text.get_height() // 2))
    # Blinking cursor.
    if _run_cursor_visible:
        cx = field_rect.x + 4 + field_text.get_width()
        pygame.draw.rect(surface, CRT_BRIGHT, (cx, field_rect.y + 4, 2, field_rect.h - 8))
    # Hint.
    hint = font_small.render(_T("os.example_acarizwork_net_freedom"), True, CRT_DIM_GREEN)
    surface.blit(hint, (body_rect.x + 12, body_rect.y + 64))
    # OK + Cancel buttons.
    ok_rect = pygame.Rect(body_rect.right - 180, body_rect.bottom - 32, 80, 24)
    cancel_rect = pygame.Rect(body_rect.right - 90, body_rect.bottom - 32, 80, 24)
    mouse_pos = get_scaled_mouse()
    _draw_xp_button(surface, ok_rect, "OK", font_small, hovered=ok_rect.collidepoint(mouse_pos))
    _draw_xp_button(surface, cancel_rect, "Cancel", font_small, hovered=cancel_rect.collidepoint(mouse_pos))
    # ESC/ENTER hint.
    surface.blit(font_small.render(_T("os.enter_open_esc_cancel"), True, CRT_DIM_GREEN),
                 (body_rect.x + 12, body_rect.bottom - 26))


def _draw_browser(surface):
    """Phase 4: Acarizwork browser in a Win XP-style window."""
    font_big = _font("Arial", 18, bold=True)
    font = _font("Arial", 14)
    font_small = _font("Arial", 12)
    _draw_ipa_wallpaper(surface)
    win_rect = pygame.Rect(WIDTH // 2 - 360, 60, 720, 520)
    body_rect = _draw_xp_window(surface, win_rect, "Acarizwork Browser", font, font_small)
    # Toolbar (URL bar + nav buttons).
    tb_y = body_rect.y + 8
    mouse_pos = get_scaled_mouse()
    back_rect = pygame.Rect(body_rect.x + 10, tb_y, 50, 24)
    _draw_xp_button(surface, back_rect, "< Back", font_small, hovered=back_rect.collidepoint(mouse_pos))
    fwd_rect = pygame.Rect(body_rect.x + 66, tb_y, 50, 24)
    _draw_xp_button(surface, fwd_rect, "Fwd >", font_small, hovered=fwd_rect.collidepoint(mouse_pos),
                    enabled=False)
    home_rect = pygame.Rect(body_rect.x + 122, tb_y, 50, 24)
    _draw_xp_button(surface, home_rect, "Home", font_small, hovered=home_rect.collidepoint(mouse_pos))
    url_rect = pygame.Rect(body_rect.x + 178, tb_y, body_rect.w - 188, 24)
    # URL bar - highlight when editing.
    url_bg = (15, 50, 25) if _url_editing else (2, 15, 8)
    url_border = CRT_BRIGHT if _url_editing else CRT_DIM_GREEN
    _draw_rounded_rect(surface, url_bg, url_rect, radius=3)
    _draw_rounded_rect(surface, url_border, url_rect, radius=3, width=1)
    url_text = font_small.render(_T("os.browser_url", _browser_url=_browser_url), True, CRT_BRIGHT if _url_editing else CRT_GREEN)
    surface.blit(url_text, (url_rect.x + 4, url_rect.centery - url_text.get_height() // 2))
    # Blinking cursor when editing.
    if _url_editing and _url_cursor_visible:
        cx = url_rect.x + 4 + url_text.get_width()
        pygame.draw.rect(surface, CRT_BRIGHT, (cx, url_rect.y + 4, 2, url_rect.h - 8))
    # Page content area.
    page_rect = pygame.Rect(body_rect.x + 8, tb_y + 32, body_rect.w - 16, body_rect.h - 48)
    _draw_rounded_rect(surface, (2, 12, 6), page_rect, radius=3)
    _draw_rounded_rect(surface, CRT_DARK, page_rect, radius=3, width=1)
    if _browser_page == "home":
        _draw_browser_home(surface, page_rect, font_big, font, font_small)
    elif _browser_page == "upload":
        _draw_browser_upload(surface, page_rect, font_big, font, font_small)
    elif _browser_page in BROWSER_PAGES:
        _draw_browser_generic_page(surface, page_rect, font_big, font, font_small)
    _draw_taskbar(surface, font_small)


def _draw_browser_home(surface, rect, font_big, font, font_small):
    """The Acarizwork home page - inside the browser window."""
    title = font_big.render(_T("os.welcome_to_acarizwork"), True, CRT_BRIGHT)
    surface.blit(title, (rect.centerx - title.get_width() // 2, rect.y + 16))
    sub = font.render(_T("os.the_state_sanctioned_information"), True, CRT_DIM_GREEN)
    surface.blit(sub, (rect.centerx - sub.get_width() // 2, rect.y + 44))
    search_rect = pygame.Rect(rect.centerx - 180, rect.y + 76, 360, 24)
    _draw_rounded_rect(surface, (2, 15, 8), search_rect, radius=3)
    _draw_rounded_rect(surface, CRT_DARK, search_rect, radius=3, width=1)
    search_hint = font_small.render(_T("os.search_the_acarizwork"), True, CRT_DIM_GREEN)
    surface.blit(search_hint, (search_rect.x + 8, search_rect.centery - search_hint.get_height() // 2))
    featured = font.render(_T("os.featured_sites"), True, CRT_GREEN)
    surface.blit(featured, (rect.x + 24, rect.y + 116))
    sites = [
        "acarizwork.net/news        - State News Network",
        "acarizwork.net/weather     - Acaristan Meteorological",
        _prof("acarizwork.net/upload      - Public Evidence Portal",
              "acarizwork.net/upload      - Live Uplink Portal"),
        "acarizwork.net/forum       - Citizen Discussion Boards",
    ]
    for i, site in enumerate(sites):
        site_txt = font.render(site, True, CRT_GREEN)
        surface.blit(site_txt, (rect.x + 36, rect.y + 142 + i * 22))
    link_rect = pygame.Rect(rect.centerx - 120, rect.y + 240, 240, 32)
    mouse_pos = get_scaled_mouse()
    _draw_xp_button(surface, link_rect, ">> VISIT UPLOAD PORTAL <<", font_small,
                     hovered=link_rect.collidepoint(mouse_pos), color=CRT_BRIGHT)


def _draw_browser_upload(surface, rect, font_big, font, font_small):
    """The Acarizwork upload portal page."""
    title = font_big.render(_prof("Public Evidence Portal", "Live Uplink Portal"), True, CRT_BRIGHT)
    surface.blit(title, (rect.centerx - title.get_width() // 2, rect.y + 16))
    desc_lines = _prof(
        [
            "Submit evidence of state misconduct to the public record.",
            "Submissions are encrypted and mirrored across the Acarizwork.",
            "Your identity is scrubbed. Once submitted, evidence cannot be recalled.",
        ],
        [
            "Cut the Vostral service record into the live 22:00 address.",
            "The studio feed is seized. The nation is watching.",
            "Once live, the record cannot be recalled.",
        ],
    )
    for i, line in enumerate(desc_lines):
        desc = font_small.render(line, True, CRT_DIM_GREEN)
        surface.blit(desc, (rect.centerx - desc.get_width() // 2, rect.y + 48 + i * 18))
    warn_rect = pygame.Rect(rect.centerx - 230, rect.y + 112, 460, 48)
    _draw_rounded_rect(surface, (40, 20, 10), warn_rect, radius=4)
    _draw_rounded_rect(surface, CRT_AMBER, warn_rect, radius=4, width=1)
    warn_text = font_small.render(_T("os.warning_this_action_is_a_class_1"), True, CRT_AMBER)
    surface.blit(warn_text, (warn_rect.centerx - warn_text.get_width() // 2, warn_rect.y + 8))
    warn_text2 = font_small.render(_T("os.proceeding_will_mark_you_as_a_ho"), True, CRT_AMBER)
    surface.blit(warn_text2, (warn_rect.centerx - warn_text2.get_width() // 2, warn_rect.y + 26))
    attach_rect = pygame.Rect(rect.centerx - 80, rect.y + 180, 160, 34)
    mouse_pos = get_scaled_mouse()
    _draw_xp_button(surface, attach_rect, "[ATTACH FILES]", font,
                     hovered=attach_rect.collidepoint(mouse_pos), color=CRT_BRIGHT)


def _draw_browser_generic_page(surface, rect, font_big, font, font_small):
    """Render a browser page from the BROWSER_PAGES dict (news/weather/forum/freedom)."""
    page_data = BROWSER_PAGES.get(_browser_page, BROWSER_PAGES["news"])
    title = page_data["title"]
    if title:
        # Chromatic aberration on the page title (bright text).
        title_w = font_big.size(title)[0]
        _draw_chromatic_text(surface, font_big, title,
                             (rect.centerx - title_w // 2, rect.y + 16),
                             CRT_BRIGHT, offset=1)
    # Content lines.
    y = rect.y + 50
    for prefix, text, color in page_data["lines"]:
        if not text and not prefix:
            y += 10
            continue
        if color is None:
            color = CRT_GREEN
        if prefix:
            # Prefix tag (e.g. "BREAKING", "ALERT") in a colored box.
            prefix_surf = font_small.render(prefix, True, CRT_BG)
            pw = prefix_surf.get_width() + 8
            tag_rect = pygame.Rect(rect.x + 20, y, pw, 16)
            pygame.draw.rect(surface, color, tag_rect, border_radius=2)
            surface.blit(prefix_surf, (tag_rect.x + 4, tag_rect.y + 1))
            # Text after the tag.
            txt = font.render(text, True, color)
            surface.blit(txt, (rect.x + 20 + pw + 6, y))
        else:
            txt = font.render(text, True, color)
            surface.blit(txt, (rect.x + 20, y))
        y += 22


def _draw_file_picker(surface):
    """Phase 5: File picker in a Win XP-style window."""
    font_big = _font("Arial", 16, bold=True)
    font = _font("Arial", 14)
    font_small = _font("Arial", 12)
    _draw_ipa_wallpaper(surface)
    win_rect = pygame.Rect(WIDTH // 2 - 340, 60, 680, 440)
    body_rect = _draw_xp_window(surface, win_rect,
                                _prof("Select Evidence Files", "Select Vostral Files"),
                                font, font_small)
    instr = font_small.render(_T("os.select_all_files", n=len(_file_picker_selected)), True, CRT_GREEN)
    surface.blit(instr, (body_rect.x + 12, body_rect.y + 10))
    mouse_pos = get_scaled_mouse()
    for i, file in enumerate(EVIDENCE_FILES):
        row_y = body_rect.y + 40 + i * 40
        row_rect = pygame.Rect(body_rect.x + 12, row_y, body_rect.w - 24, 32)
        hovered = row_rect.collidepoint(mouse_pos)
        selected = i in _file_picker_selected
        if selected:
            _draw_rounded_rect(surface, (12, 55, 28), row_rect, radius=3)
            pygame.draw.rect(surface, CRT_BRIGHT, row_rect, 1, border_radius=3)
        elif hovered:
            _draw_rounded_rect(surface, (8, 35, 18), row_rect, radius=3)
            pygame.draw.rect(surface, CRT_GREEN, row_rect, 1, border_radius=3)
        else:
            pygame.draw.rect(surface, CRT_DARK, row_rect, 1, border_radius=3)
        checkbox_rect = pygame.Rect(row_rect.x + 10, row_rect.centery - 8, 16, 16)
        _draw_rounded_rect(surface, (2, 15, 8), checkbox_rect, radius=2)
        border_col = CRT_BRIGHT if selected else (CRT_GREEN if hovered else CRT_DIM_GREEN)
        _draw_rounded_rect(surface, border_col, checkbox_rect, radius=2, width=1)
        if selected:
            pygame.draw.line(surface, CRT_BRIGHT, (checkbox_rect.x + 3, checkbox_rect.centery), (checkbox_rect.x + 7, checkbox_rect.bottom - 3), 2)
            pygame.draw.line(surface, CRT_BRIGHT, (checkbox_rect.x + 7, checkbox_rect.bottom - 3), (checkbox_rect.right - 3, checkbox_rect.y + 3), 2)
        doc_x = row_rect.x + 36; doc_y = row_rect.centery - 12
        pygame.draw.polygon(surface, (8, 35, 18), [(doc_x, doc_y), (doc_x + 14, doc_y), (doc_x + 18, doc_y + 4), (doc_x + 18, doc_y + 24), (doc_x, doc_y + 24)])
        pygame.draw.polygon(surface, CRT_GREEN, [(doc_x, doc_y), (doc_x + 14, doc_y), (doc_x + 18, doc_y + 4), (doc_x + 18, doc_y + 24), (doc_x, doc_y + 24)], 1)
        pygame.draw.line(surface, CRT_GREEN, (doc_x + 14, doc_y), (doc_x + 14, doc_y + 4), 1)
        pygame.draw.line(surface, CRT_GREEN, (doc_x + 14, doc_y + 4), (doc_x + 18, doc_y + 4), 1)
        name = font.render(file["name"], True, CRT_BRIGHT if selected else CRT_GREEN)
        surface.blit(name, (doc_x + 26, row_rect.centery - name.get_height() // 2))
        size = font_small.render(file["size"], True, CRT_DIM_GREEN)
        surface.blit(size, (row_rect.right - 180, row_rect.centery - size.get_height() // 2))
        desc = font_small.render(file["desc"], True, CRT_DIM_GREEN)
        surface.blit(desc, (row_rect.right - 140, row_rect.centery - desc.get_height() // 2))
    back_rect = pygame.Rect(body_rect.x + 12, body_rect.bottom - 38, 80, 28)
    _draw_xp_button(surface, back_rect, "[BACK]", font_small, hovered=back_rect.collidepoint(mouse_pos))
    upload_rect = pygame.Rect(body_rect.centerx - 60, body_rect.bottom - 38, 120, 28)
    all_selected = len(_file_picker_selected) == 3
    _draw_xp_button(surface, upload_rect, "[UPLOAD]", font_small,
                     hovered=upload_rect.collidepoint(mouse_pos) and all_selected,
                     enabled=all_selected, color=CRT_BRIGHT if all_selected else CRT_DARK)
    _draw_taskbar(surface, font_small)


def _draw_upload(surface):
    """Phase 6: Upload progress with rotating status messages + intrusion popups."""
    font_big = _font("Consolas", 24, bold=True)
    font = _font("Consolas", 18)
    font_small = _font("Consolas", 14)

    # Title (chromatic aberration - brightest text).
    _transmit_title = _prof("TRANSMITTING EVIDENCE", "CUTTING INTO LIVE FEED")
    title_w = font_big.size(_transmit_title)[0]
    _draw_chromatic_text(surface, font_big, _transmit_title,
                         (WIDTH // 2 - title_w // 2, 120), CRT_BRIGHT, offset=1)

    # ── Countdown: M3 runs on the slice's real 22:00 clock, M2 on its own ──
    live = _live_address_clock()
    if live is not None:
        bc_text = font_small.render("STATE ADDRESS IN: %s" % live, True, CRT_AMBER)
        if int(live.split(":")[1]) < 60:
            bc_text = font_small.render("STATE ADDRESS IN: %s" % live, True, CRT_RED)
    else:
        secs = _state_broadcast_timer // 60
        mins = secs // 60
        rem_secs = secs % 60
        bc_text = font_small.render(_T("os.state_broadcast_in_mins_02d_rem", mins=mins, rem_secs=rem_secs),
                                    True, CRT_AMBER)
        if secs < 60 and (_state_broadcast_timer % 30) < 15:
            bc_text = font_small.render(
                _T("os.state_broadcast_in_mins_02d_rem", mins=mins, rem_secs=rem_secs), True, CRT_RED)
    surface.blit(bc_text, (WIDTH - bc_text.get_width() - 20, 20))

    # M3: a live audience tally, so "going live" has a number attached.
    if _os_profile == PROFILE_M3:
        viewers = 120000 + int(_upload_progress * 3880000)
        tally = font_small.render("VIEWERS: %s" % f"{viewers:,}", True, CRT_BRIGHT)
        surface.blit(tally, (20, 20))
        talk = font_small.render(_T("os.cam_3_uplink_live"), True, CRT_AMBER)
        surface.blit(talk, (20, 38))

    # Status message.
    status = UPLOAD_STATUS_MESSAGES[_upload_status_idx]
    status_surf = font.render(status, True, CRT_GREEN)
    surface.blit(status_surf, (WIDTH // 2 - status_surf.get_width() // 2, 180))

    # Progress bar.
    bar_w = 500
    bar_h = 24
    bar_x = WIDTH // 2 - bar_w // 2
    bar_y = 240
    pygame.draw.rect(surface, CRT_BG, (bar_x, bar_y, bar_w, bar_h))
    pygame.draw.rect(surface, CRT_DIM_GREEN, (bar_x, bar_y, bar_w, bar_h), 1)
    fill_w = int(bar_w * _upload_progress)
    if fill_w > 0:
        pygame.draw.rect(surface, CRT_GREEN, (bar_x, bar_y, fill_w, bar_h))
    pct = int(_upload_progress * 100)
    pct_text = font.render(_T("os.pct", pct=pct), True, CRT_BRIGHT)
    surface.blit(pct_text, (WIDTH // 2 - pct_text.get_width() // 2, bar_y + 30))

    # Status log.
    log_y = 320
    log_font = font_small
    shown_messages = UPLOAD_STATUS_MESSAGES[:_upload_status_idx + 1]
    for i, msg in enumerate(shown_messages):
        done = i < _upload_status_idx
        color = CRT_DIM_GREEN if done else CRT_BRIGHT
        prefix = "[OK] " if done else ">> "
        log_line = log_font.render(prefix + msg, True, color)
        surface.blit(log_line, (bar_x, log_y + i * 20))

    # ── IPA counter-intrusion popup ──
    # When active, pauses upload progress and shows a red modal demanding
    # the player click to reroute. Adds tension - "they're coming for you".
    if _upload_intrusion_active:
        # Dim the background.
        dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        dim.fill((40, 0, 0, 120))
        surface.blit(dim, (0, 0))
        # Modal window.
        mw, mh = 500, 180
        mx = WIDTH // 2 - mw // 2
        my = HEIGHT // 2 - mh // 2
        modal_rect = pygame.Rect(mx, my, mw, mh)
        _draw_rounded_rect(surface, (20, 5, 5), modal_rect, radius=6)
        _draw_rounded_rect(surface, CRT_RED, modal_rect, radius=6, width=2)
        # Pulsing border.
        pulse = 0.5 + 0.5 * math.sin(_upload_intrusion_timer * 0.2)
        if pulse > 0.5:
            _draw_rounded_rect(surface, (255, 100, 100), modal_rect, radius=6, width=1)
        # Title.
        intr_title = font_big.render(
            _prof("IPA FIREWALL TRACE", "STUDIO CUTS THE FEED"), True, CRT_RED)
        surface.blit(intr_title, (mx + mw // 2 - intr_title.get_width() // 2, my + 16))
        # Body.
        intr_body = font.render(
            _prof("Counter-intrusion detected. Rerouting transmission.",
                  "Master control is pushing back. Hold the feed."),
            True, CRT_AMBER)
        surface.blit(intr_body, (mx + mw // 2 - intr_body.get_width() // 2, my + 56))
        # Click hint.
        if (_upload_intrusion_timer % 30) < 15:
            hint = font_small.render(_T("os.click_any_key_to_reroute"), True, CRT_BRIGHT)
            surface.blit(hint, (mx + mw // 2 - hint.get_width() // 2, my + 100))
    elif _upload_progress > 0.5:
        warn = font_small.render(
            _prof("IPA COUNTER-INTRUSION DETECTED - TRANSMISSION PROCEEDING",
                  "MASTER CONTROL PUSHING BACK - FEED HELD"),
            True, CRT_AMBER)
        surface.blit(warn, (WIDTH // 2 - warn.get_width() // 2, HEIGHT - 60))


def _draw_done(surface):
    """Phase 7: Upload complete - the payoff."""
    font_huge = _font("Consolas", 36, bold=True)
    font = _font("Consolas", 18)
    font_small = _font("Consolas", 14)

    # Big "UPLOAD COMPLETE" text (fades in, with chromatic aberration).
    fade = min(1.0, _done_timer / 30.0)
    title_w = font_huge.size("UPLOAD COMPLETE")[0]
    _draw_chromatic_text(surface, font_huge, "UPLOAD COMPLETE",
                         (WIDTH // 2 - title_w // 2, 180), CRT_BRIGHT, offset=1)
    # Apply fade by drawing a black overlay with inverse alpha.
    if fade < 1.0:
        fade_overlay = pygame.Surface((title_w + 10, font_huge.get_height() + 4), pygame.SRCALPHA)
        fade_overlay.fill((0, 0, 0, int(255 * (1 - fade))))
        surface.blit(fade_overlay, (WIDTH // 2 - title_w // 2 - 5, 178))

    # State broadcast countdown (still ticking - adds urgency even after upload).
    secs = _state_broadcast_timer // 60
    mins = secs // 60
    rem_secs = secs % 60
    bc_text = font_small.render(_T("os.state_broadcast_in_mins_02d_rem", mins=mins, rem_secs=rem_secs), True, CRT_AMBER)
    surface.blit(bc_text, (WIDTH - bc_text.get_width() - 20, 20))

    # Sub-text.
    if _done_timer > 40:
        sub_lines = _prof(
            [
                "Evidence package transmitted to 7 mirror sites.",
                "Journalist contacts notified.",
                "The Route 12 conspiracy is now public record.",
            ],
            [
                "Vostral record cut into the live address.",
                "Balaceanu's career is now public record.",
                "The nation saw it live.",
            ],
        )
        for i, line in enumerate(sub_lines):
            sub = font.render(line, True, CRT_GREEN)
            sub.set_alpha(min(255, (_done_timer - 40) * 8))
            surface.blit(sub, (WIDTH // 2 - sub.get_width() // 2, 260 + i * 30))

    # "Continue" hint.
    if _done_timer > 60:
        hint = font_small.render(_T("os.click_any_key_to_continue"), True, CRT_DIM_GREEN)
        if (_done_timer % 30) < 15:
            surface.blit(hint, (WIDTH // 2 - hint.get_width() // 2, HEIGHT - 80))


def _draw_info(surface):
    """Info window for EVIDENCE / SYSTEM / LOGS icons.

    Now renders rich content:
      - evidence → file manager (tree + file list) OR document viewer (if _info_sub set)
      - system   → control panel grid OR sub-window (if _info_sub set)
      - logs     → waveform visualizer + scrolling radio log
    """
    # Defensive guard: if _info_content is None, fall back to desktop.
    if _info_content is None:
        global _os_phase
        _os_phase = PHASE_DESKTOP
        return

    font_big = _font("Arial", 16, bold=True)
    font = _font("Consolas", 14)
    font_small = _font("Arial", 12)

    # Draw the desktop wallpaper behind the window.
    _draw_ipa_wallpaper(surface)

    # Info window - centered, 560x460 (bigger for richer content).
    win_x = WIDTH // 2 - 280
    win_y = 100
    win_w, win_h = 560, 460
    win_rect = pygame.Rect(win_x, win_y, win_w, win_h)
    body_rect = _draw_xp_window(surface, win_rect, _get_info_title(), font, font_small)

    # Render the appropriate content.
    if _info_content == "evidence":
        if _info_sub is not None:
            _draw_evidence_document(surface, body_rect, font, font_small)
        else:
            _draw_evidence_file_manager(surface, body_rect, font, font_small)
    elif _info_content == "system":
        if _info_sub is not None:
            _draw_control_panel_sub(surface, body_rect, font, font_small)
        else:
            _draw_control_panel_grid(surface, body_rect, font, font_small)
    elif _info_content == "logs":
        _draw_logs_waveform(surface, body_rect, font, font_small)

    # Back button (when in a sub-view).
    if _info_sub is not None:
        back_rect = pygame.Rect(win_x + 12, win_y + win_h - 38, 80, 28)
        mouse_pos = get_scaled_mouse()
        _draw_xp_button(surface, back_rect, "< BACK", font_small,
                        hovered=back_rect.collidepoint(mouse_pos))

    # Hint.
    hint = font_small.render("[ESC] to close" + ("  ·  [ESC] back" if _info_sub else ""),
                             True, CRT_DIM_GREEN)
    surface.blit(hint, (body_rect.x + 100, win_y + win_h - 32))

    # Taskbar.
    _draw_taskbar(surface, font_small)


def _get_info_title():
    """Return the window title for the current info content/sub."""
    if _info_content == "evidence":
        if _info_sub is not None:
            doc = EVIDENCE_DOCS.get(_info_sub, {})
            return f"Evidence - {doc.get('title', _info_sub)}"
        return "Evidence - File Manager"
    elif _info_content == "system":
        if _info_sub is not None:
            for item in CONTROL_PANEL_ITEMS:
                if item["id"] == _info_sub:
                    return f"Control Panel - {item['label']}"
            return "Control Panel"
        return "Control Panel"
    elif _info_content == "logs":
        return "Radio Transmission Logs"
    return "Info"


def _draw_evidence_file_manager(surface, body_rect, font, font_small):
    """Win-95 style file manager: tree pane (left) + file list (right)."""
    mouse_pos = get_scaled_mouse()
    # ── Left pane: folder tree ──
    tree_x = body_rect.x + 8
    tree_y = body_rect.y + 8
    tree_w = 140
    tree_h = body_rect.h - 16
    _draw_rounded_rect(surface, (2, 15, 8), (tree_x, tree_y, tree_w, tree_h), radius=3)
    _draw_rounded_rect(surface, CRT_DARK, (tree_x, tree_y, tree_w, tree_h), radius=3, width=1)
    # Tree header.
    header = font_small.render(_T("os.folders"), True, CRT_DIM_GREEN)
    surface.blit(header, (tree_x + 8, tree_y + 6))
    # Folders.
    folders = _prof(
        [
            ("C:\\EVIDENCE", True),  # expanded
            ("  decrees", False),
            ("  logs", False),
            ("  drafts", False),
            ("C:\\SYSTEM", False),
            ("  drivers", False),
            ("  config", False),
        ],
        [
            ("C:\\VOSTRAL", True),  # expanded
            ("  records", False),
            ("  keys", False),
            ("  drafts", False),
            ("C:\\SYSTEM", False),
            ("  drivers", False),
            ("  config", False),
        ],
    )
    fy = tree_y + 24
    for name, expanded in folders:
        is_active = name.strip() == _prof("decrees", "records")
        col = CRT_BRIGHT if is_active else CRT_GREEN
        # Folder icon (small square).
        ix = tree_x + 8
        pygame.draw.rect(surface, col, (ix, fy + 2, 8, 6), border_radius=1)
        pygame.draw.rect(surface, col, (ix, fy, 4, 3), border_radius=1)
        txt = font_small.render(name, True, col)
        surface.blit(txt, (ix + 12, fy))
        fy += 18

    # ── Right pane: file list ──
    list_x = tree_x + tree_w + 4
    list_y = tree_y
    list_w = body_rect.w - tree_w - 20
    list_h = tree_h
    _draw_rounded_rect(surface, (2, 12, 6), (list_x, list_y, list_w, list_h), radius=3)
    _draw_rounded_rect(surface, CRT_DARK, (list_x, list_y, list_w, list_h), radius=3, width=1)
    # Column headers.
    col_y = list_y + 6
    surface.blit(font_small.render(_T("os.name"), True, CRT_DIM_GREEN), (list_x + 28, col_y))
    surface.blit(font_small.render(_T("os.size"), True, CRT_DIM_GREEN), (list_x + 200, col_y))
    surface.blit(font_small.render(_T("os.modified"), True, CRT_DIM_GREEN), (list_x + 260, col_y))
    pygame.draw.line(surface, CRT_DARK, (list_x + 4, col_y + 16), (list_x + list_w - 4, col_y + 16), 1)
    # Files.
    files = _prof(
        [
            ("decree_47.txt", "2.1K", "03/14 03:12", "decree"),
            ("auth_chain.log", "4.8K", "03/14 03:08", "auth_chain"),
            ("mag_packet.draft", "1.4K", "03/14 02:55", "mag_packet"),
        ],
        [
            ("service_record.txt", "3.3K", "21:58 21:12", "decree"),
            ("feed_keys.log", "1.9K", "21:58 21:08", "auth_chain"),
            ("route12_truth.draft", "2.6K", "21:58 20:55", "mag_packet"),
        ],
    )
    for i, (fname, fsize, fmod, fid) in enumerate(files):
        ry = list_y + 28 + i * 40
        row_rect = pygame.Rect(list_x + 4, ry, list_w - 8, 32)
        hovered = row_rect.collidepoint(mouse_pos)
        selected = (_last_clicked_file == i)
        if selected:
            _draw_rounded_rect(surface, (12, 55, 28), row_rect, radius=2)
            pygame.draw.rect(surface, CRT_BRIGHT, row_rect, 1, border_radius=2)
        elif hovered:
            _draw_rounded_rect(surface, (8, 35, 18), row_rect, radius=2)
        # File icon (document shape).
        ix = list_x + 8
        iy = ry + 8
        pygame.draw.polygon(surface, (8, 35, 18),
                            [(ix, iy), (ix + 10, iy), (ix + 14, iy + 4),
                             (ix + 14, iy + 16), (ix, iy + 16)])
        pygame.draw.polygon(surface, CRT_GREEN,
                            [(ix, iy), (ix + 10, iy), (ix + 14, iy + 4),
                             (ix + 14, iy + 16), (ix, iy + 16)], 1)
        # Name.
        name_col = CRT_BRIGHT if (selected or hovered) else CRT_GREEN
        surface.blit(font.render(fname, True, name_col), (list_x + 28, ry + 8))
        surface.blit(font_small.render(fsize, True, CRT_DIM_GREEN), (list_x + 200, ry + 10))
        surface.blit(font_small.render(fmod, True, CRT_DIM_GREEN), (list_x + 260, ry + 10))
    # Double-click hint.
    hint = font_small.render(_T("os.double_click_a_file_to_view_its"), True, CRT_DIM_GREEN)
    surface.blit(hint, (list_x + 4, list_y + list_h - 18))


def _draw_evidence_document(surface, body_rect, font, font_small):
    """Document viewer - renders the evidence file based on its kind."""
    doc = EVIDENCE_DOCS.get(_info_sub, EVIDENCE_DOCS["decree"])
    kind = doc.get("kind", "decree")
    doc_x = body_rect.x + 12
    doc_y = body_rect.y + 12
    doc_w = body_rect.w - 24
    doc_h = body_rect.h - 50

    if kind == "decree":
        _draw_doc_decree(surface, doc, doc_x, doc_y, doc_w, doc_h, font, font_small)
    elif kind == "terminal":
        _draw_doc_terminal(surface, doc, doc_x, doc_y, doc_w, doc_h, font, font_small)
    elif kind == "draft":
        _draw_doc_draft(surface, doc, doc_x, doc_y, doc_w, doc_h, font, font_small)


def _draw_doc_decree(surface, doc, x, y, w, h, font, font_small):
    """Official decree on letterhead with a seal."""
    # Paper background (off-white, slightly yellowed).
    paper = pygame.Surface((w, h), pygame.SRCALPHA)
    paper.fill((230, 222, 195, 240))
    surface.blit(paper, (x, y))
    pygame.draw.rect(surface, (140, 130, 100), (x, y, w, h), 1)
    # Letterhead.
    head_font = pygame.font.SysFont("Times New Roman", 18, bold=True)
    sub_font = pygame.font.SysFont("Times New Roman", 12, italic=True)
    body_font = pygame.font.SysFont("Times New Roman", 13)
    foot_font = pygame.font.SysFont("Times New Roman", 10)
    # Header text.
    h1 = head_font.render(doc["header"], True, (30, 25, 15))
    surface.blit(h1, (x + w // 2 - h1.get_width() // 2, y + 16))
    h2 = sub_font.render(doc["subheader"], True, (80, 65, 40))
    surface.blit(h2, (x + w // 2 - h2.get_width() // 2, y + 40))
    # Divider.
    pygame.draw.line(surface, (120, 100, 60), (x + 40, y + 60), (x + w - 40, y + 60), 1)
    # Seal (circle with text).
    seal_cx = x + w - 50
    seal_cy = y + 90
    pygame.draw.circle(surface, (140, 30, 30), (seal_cx, seal_cy), 28, 2)
    pygame.draw.circle(surface, (140, 30, 30), (seal_cx, seal_cy), 22, 1)
    seal_font = pygame.font.SysFont("Arial Black", 14, bold=True)
    seal_txt = seal_font.render(doc["seal_text"], True, (140, 30, 30))
    surface.blit(seal_txt, (seal_cx - seal_txt.get_width() // 2, seal_cy - seal_txt.get_height() // 2))
    # Body text.
    ty = y + 80
    for line in doc["body_lines"]:
        if not line:
            ty += 8
            continue
        # Signature lines get bold.
        is_sig = "Retardovici" in line or "President" in line
        f = head_font if is_sig else body_font
        col = (20, 15, 10) if is_sig else (35, 30, 20)
        txt = f.render(line, True, col)
        surface.blit(txt, (x + 40, ty))
        ty += 20
    # Footer.
    foot = foot_font.render(doc["footer"], True, (100, 80, 50))
    surface.blit(foot, (x + 40, y + h - 24))


def _draw_doc_terminal(surface, doc, x, y, w, h, font, font_small):
    """Green-on-black terminal log."""
    # Terminal background.
    pygame.draw.rect(surface, (4, 12, 8), (x, y, w, h), border_radius=3)
    pygame.draw.rect(surface, CRT_DIM_GREEN, (x, y, w, h), 1, border_radius=3)
    term_font = pygame.font.SysFont("Consolas", 13)
    # Header.
    surface.blit(term_font.render(doc["header"], True, CRT_BRIGHT), (x + 12, y + 12))
    pygame.draw.line(surface, CRT_DIM_GREEN, (x + 8, y + 32), (x + w - 8, y + 32), 1)
    # Body lines.
    ty = y + 40
    for line in doc["body_lines"]:
        if not line:
            ty += 8
            continue
        # [REDACTED] text gets a black bar.
        if "[REDACTED]" in line:
            # Render the parts around [REDACTED].
            parts = line.split("[REDACTED]")
            cx = x + 12
            for i, part in enumerate(parts):
                if part:
                    txt = term_font.render(part, True, CRT_GREEN)
                    surface.blit(txt, (cx, ty))
                    cx += txt.get_width()
                if i < len(parts) - 1:
                    # Draw the redaction bar.
                    bar_w = term_font.size("[REDACTED]")[0]
                    pygame.draw.rect(surface, (0, 0, 0), (cx, ty, bar_w, 16))
                    pygame.draw.rect(surface, CRT_DIM_GREEN, (cx, ty, bar_w, 16), 1)
                    cx += bar_w
        else:
            col = CRT_AMBER if "WARNING" in line or "COMPROMISED" in line else CRT_GREEN
            txt = term_font.render(line, True, col)
            surface.blit(txt, (x + 12, ty))
        ty += 18
    # Footer.
    foot = term_font.render(doc["footer"], True, CRT_DIM_GREEN)
    surface.blit(foot, (x + 12, y + h - 24))
    # Blinking cursor at the end.
    if (_os_timer % 24) < 12:
        pygame.draw.rect(surface, CRT_GREEN, (x + 12 + foot.get_width() + 4, y + h - 24, 8, 14))


def _draw_doc_draft(surface, doc, x, y, w, h, font, font_small):
    """Typewritten draft with redactions."""
    # Paper background (slightly creased).
    paper = pygame.Surface((w, h), pygame.SRCALPHA)
    paper.fill((240, 235, 215, 240))
    surface.blit(paper, (x, y))
    pygame.draw.rect(surface, (120, 110, 85), (x, y, w, h), 1)
    draft_font = pygame.font.SysFont("Courier New", 12)
    head_font = pygame.font.SysFont("Courier New", 12, bold=True)
    # Header (DRAFT stamp).
    stamp_font = pygame.font.SysFont("Arial Black", 28, bold=True)
    stamp = stamp_font.render(_T("os.draft"), True, (180, 30, 30))
    stamp.set_alpha(120)
    surface.blit(stamp, (x + w - 100, y + 20))
    # Header lines.
    ty = y + 16
    for line in doc["body_lines"][:4]:  # TO/FROM/RE
        txt = head_font.render(line, True, (40, 30, 20))
        surface.blit(txt, (x + 20, ty))
        ty += 16
    ty += 8
    # Body.
    for line in doc["body_lines"][4:]:
        if not line:
            ty += 8
            continue
        # [REDACTED] handling.
        if "[REDACTED]" in line:
            parts = line.split("[REDACTED]")
            cx = x + 20
            for i, part in enumerate(parts):
                if part:
                    txt = draft_font.render(part, True, (35, 30, 20))
                    surface.blit(txt, (cx, ty))
                    cx += txt.get_width()
                if i < len(parts) - 1:
                    bar_w = draft_font.size("[REDACTED]")[0]
                    pygame.draw.rect(surface, (15, 15, 15), (cx, ty, bar_w, 14))
                    cx += bar_w
        else:
            # Numbered lines get emphasis.
            col = (120, 30, 20) if (line.strip().startswith(tuple("1234")) and "." in line[:3]) else (35, 30, 20)
            txt = draft_font.render(line, True, col)
            surface.blit(txt, (x + 20, ty))
        ty += 16
    # Footer.
    foot = pygame.font.SysFont("Courier New", 10).render(doc["footer"], True, (100, 80, 50))
    surface.blit(foot, (x + 20, y + h - 24))


def _draw_control_panel_grid(surface, body_rect, font, font_small):
    """Grid of clickable control panel icons."""
    mouse_pos = get_scaled_mouse()
    # Grid of 5 icons (3 columns x 2 rows, last row has 2).
    grid_x = body_rect.x + 40
    grid_y = body_rect.y + 30
    icon_w, icon_h = 80, 80
    gap_x, gap_y = 120, 110
    for i, item in enumerate(CONTROL_PANEL_ITEMS):
        col = i % 3
        row = i // 3
        ix = grid_x + col * (icon_w + gap_x)
        iy = grid_y + row * (icon_h + gap_y)
        icon_rect = pygame.Rect(ix, iy, icon_w, icon_h)
        hovered = icon_rect.collidepoint(mouse_pos)
        # Icon background.
        bg = (15, 60, 30) if hovered else (8, 35, 18)
        _draw_rounded_rect(surface, bg, icon_rect, radius=6)
        border = CRT_BRIGHT if hovered else CRT_GREEN
        _draw_rounded_rect(surface, border, icon_rect, radius=6, width=1)
        # Icon symbol (big letter).
        sym_font = pygame.font.SysFont("Arial Black", 32, bold=True)
        sym = sym_font.render(item["icon"], True, CRT_BRIGHT if hovered else CRT_GREEN)
        surface.blit(sym, (icon_rect.centerx - sym.get_width() // 2,
                           icon_rect.centery - sym.get_height() // 2 - 8))
        # Label.
        lbl = font_small.render(item["label"], True, CRT_BRIGHT if hovered else CRT_GREEN)
        surface.blit(lbl, (icon_rect.centerx - lbl.get_width() // 2, icon_rect.bottom - 18))
    # Description hint for hovered icon.
    for i, item in enumerate(CONTROL_PANEL_ITEMS):
        col = i % 3
        row = i // 3
        ix = grid_x + col * (icon_w + gap_x)
        iy = grid_y + row * (icon_h + gap_y)
        if pygame.Rect(ix, iy, icon_w, icon_h).collidepoint(mouse_pos):
            desc = font_small.render(item["desc"], True, CRT_DIM_GREEN)
            surface.blit(desc, (body_rect.centerx - desc.get_width() // 2, body_rect.bottom - 30))
            break


def _draw_control_panel_sub(surface, body_rect, font, font_small):
    """Sub-window for a control panel item (Display, Sound, Network, etc.)."""
    if _info_sub == "display":
        _draw_cp_display(surface, body_rect, font, font_small)
    elif _info_sub == "sound":
        _draw_cp_sound(surface, body_rect, font, font_small)
    elif _info_sub == "network":
        _draw_cp_network(surface, body_rect, font, font_small)
    elif _info_sub == "security":
        _draw_cp_security(surface, body_rect, font, font_small)
    elif _info_sub == "about":
        _draw_cp_about(surface, body_rect, font, font_small)


def _draw_cp_display(surface, body_rect, font, font_small):
    """Display settings - fake resolution + brightness sliders."""
    surface.blit(font.render(_T("os.display_properties"), True, CRT_BRIGHT), (body_rect.x + 12, body_rect.y + 8))
    surface.blit(font_small.render(_T("os.resolution"), True, CRT_GREEN), (body_rect.x + 12, body_rect.y + 40))
    surface.blit(font.render(_T("os.1000_x_700_recommended"), True, CRT_BRIGHT), (body_rect.x + 120, body_rect.y + 38))
    # Fake slider.
    sx = body_rect.x + 12
    sy = body_rect.y + 70
    sw = body_rect.w - 24
    pygame.draw.rect(surface, CRT_DARK, (sx, sy, sw, 6), border_radius=2)
    pygame.draw.rect(surface, CRT_GREEN, (sx, sy, sw * 7 // 10, 6), border_radius=2)
    pygame.draw.circle(surface, CRT_BRIGHT, (sx + sw * 7 // 10, sy + 3), 6)
    pygame.draw.circle(surface, CRT_DARK, (sx + sw * 7 // 10, sy + 3), 6, 1)
    surface.blit(font_small.render(_T("os.brightness"), True, CRT_GREEN), (body_rect.x + 12, body_rect.y + 90))
    pygame.draw.rect(surface, CRT_DARK, (sx, body_rect.y + 120, sw, 6), border_radius=2)
    pygame.draw.rect(surface, CRT_GREEN, (sx, body_rect.y + 120, sw * 5 // 10, 6), border_radius=2)
    pygame.draw.circle(surface, CRT_BRIGHT, (sx + sw * 5 // 10, body_rect.y + 123), 6)
    pygame.draw.circle(surface, CRT_DARK, (sx + sw * 5 // 10, body_rect.y + 123), 6, 1)
    surface.blit(font_small.render(_T("os.color_depth_8_bit_crt_phosphor"), True, CRT_DIM_GREEN),
                 (body_rect.x + 12, body_rect.y + 140))
    surface.blit(font_small.render(_T("os.refresh_rate_60_hz_interlaced"), True, CRT_DIM_GREEN),
                 (body_rect.x + 12, body_rect.y + 158))


def _draw_cp_sound(surface, body_rect, font, font_small):
    """Sound settings - volume slider + mute toggle."""
    surface.blit(font.render(_T("os.sound_properties"), True, CRT_BRIGHT), (body_rect.x + 12, body_rect.y + 8))
    surface.blit(font_small.render(_T("os.master_volume"), True, CRT_GREEN), (body_rect.x + 12, body_rect.y + 40))
    sx = body_rect.x + 12
    sy = body_rect.y + 70
    sw = body_rect.w - 24
    pygame.draw.rect(surface, CRT_DARK, (sx, sy, sw, 6), border_radius=2)
    pygame.draw.rect(surface, CRT_GREEN, (sx, sy, sw * 8 // 10, 6), border_radius=2)
    pygame.draw.circle(surface, CRT_BRIGHT, (sx + sw * 8 // 10, sy + 3), 6)
    surface.blit(font_small.render(_T("os.80"), True, CRT_BRIGHT), (body_rect.x + sw + 4, sy - 4))
    # Mute checkbox.
    mute_rect = pygame.Rect(body_rect.x + 12, body_rect.y + 100, 16, 16)
    _draw_rounded_rect(surface, (2, 15, 8), mute_rect, radius=2)
    _draw_rounded_rect(surface, CRT_GREEN, mute_rect, radius=2, width=1)
    surface.blit(font_small.render(_T("os.mute_all_sounds"), True, CRT_GREEN),
                 (body_rect.x + 36, body_rect.y + 102))
    surface.blit(font_small.render(_T("os.audio_device_acarizwork_modem_24"), True, CRT_DIM_GREEN),
                 (body_rect.x + 12, body_rect.y + 130))
    surface.blit(font_small.render(_T("os.driver_ipa_audio_sys_v1_2"), True, CRT_DIM_GREEN),
                 (body_rect.x + 12, body_rect.y + 148))


def _draw_cp_network(surface, body_rect, font, font_small):
    """Network settings - Acarizwork modem status + signal bar."""
    surface.blit(font.render(_T("os.network_properties"), True, CRT_BRIGHT), (body_rect.x + 12, body_rect.y + 8))
    surface.blit(font_small.render(_T("os.connection_acarizwork_modem_2400"), True, CRT_GREEN),
                 (body_rect.x + 12, body_rect.y + 40))
    surface.blit(font_small.render(_T("os.status_connected"), True, CRT_BRIGHT),
                 (body_rect.x + 12, body_rect.y + 58))
    # Signal bar (5 bars, 3 lit).
    surface.blit(font_small.render(_T("os.signal"), True, CRT_GREEN), (body_rect.x + 12, body_rect.y + 80))
    bx = body_rect.x + 70
    by = body_rect.y + 84
    for i in range(5):
        bh = 4 + i * 4
        col = CRT_BRIGHT if i < 3 else CRT_DARK
        pygame.draw.rect(surface, col, (bx + i * 10, by + (20 - bh), 8, bh))
        pygame.draw.rect(surface, CRT_DIM_GREEN, (bx + i * 10, by + (20 - bh), 8, bh), 1)
    surface.blit(font_small.render(_T("os.ip_address_10_47_12_8"), True, CRT_GREEN),
                 (body_rect.x + 12, body_rect.y + 120))
    surface.blit(font_small.render(_T("os.gateway_10_47_0_1_ipa_routing"), True, CRT_GREEN),
                 (body_rect.x + 12, body_rect.y + 138))
    surface.blit(font_small.render(_T("os.ping_847ms_degraded"), True, CRT_AMBER),
                 (body_rect.x + 12, body_rect.y + 156))
    surface.blit(font_small.render(_T("os.bytes_sent_12_847"), True, CRT_DIM_GREEN),
                 (body_rect.x + 12, body_rect.y + 174))
    surface.blit(font_small.render(_T("os.bytes_received_8_234"), True, CRT_DIM_GREEN),
                 (body_rect.x + 12, body_rect.y + 192))


def _draw_cp_security(surface, body_rect, font, font_small):
    """Security settings - clearance level + redacted personnel file."""
    surface.blit(font.render(_T("os.security_information"), True, CRT_BRIGHT), (body_rect.x + 12, body_rect.y + 8))
    surface.blit(font_small.render(_T("os.operator_operator"), True, CRT_GREEN), (body_rect.x + 12, body_rect.y + 40))
    surface.blit(font_small.render(_T("os.clearance_level_2_field_operatio"), True, CRT_AMBER),
                 (body_rect.x + 12, body_rect.y + 58))
    # Redacted personnel file.
    surface.blit(font_small.render(_T("os.personnel_file_classified"), True, CRT_RED),
                 (body_rect.x + 12, body_rect.y + 90))
    pygame.draw.line(surface, CRT_DIM_GREEN, (body_rect.x + 12, body_rect.y + 108),
                     (body_rect.right - 12, body_rect.y + 108), 1)
    file_lines = [
        "Name:           [REDACTED]",
        "Rank:           [REDACTED]",
        "Assignment:     Route 12 Control Building",
        "Last activity:  03:12 - terminal login",
        "Notes:          Subject flagged for review.",
        "                Authorization trace in progress.",
    ]
    ty = body_rect.y + 116
    term_font = pygame.font.SysFont("Consolas", 12)
    for line in file_lines:
        if "[REDACTED]" in line:
            parts = line.split("[REDACTED]")
            cx = body_rect.x + 16
            for i, part in enumerate(parts):
                if part:
                    txt = term_font.render(part, True, CRT_GREEN)
                    surface.blit(txt, (cx, ty))
                    cx += txt.get_width()
                if i < len(parts) - 1:
                    bar_w = term_font.size("[REDACTED]")[0]
                    pygame.draw.rect(surface, (0, 0, 0), (cx, ty, bar_w, 14))
                    pygame.draw.rect(surface, CRT_DIM_GREEN, (cx, ty, bar_w, 14), 1)
                    cx += bar_w
        else:
            txt = term_font.render(line, True, CRT_GREEN)
            surface.blit(txt, (body_rect.x + 16, ty))
        ty += 18


def _draw_cp_about(surface, body_rect, font, font_small):
    """About - system info (the old static content)."""
    surface.blit(font.render(_T("os.about_ipa_os"), True, CRT_BRIGHT), (body_rect.x + 12, body_rect.y + 8))
    # IPA logo (small).
    logo_cx = body_rect.centerx
    logo_cy = body_rect.y + 70
    pygame.draw.circle(surface, (10, 40, 20), (logo_cx, logo_cy), 30)
    pygame.draw.circle(surface, CRT_GREEN, (logo_cx, logo_cy), 30, 2)
    logo_font = pygame.font.SysFont("Arial Black", 20, bold=True)
    logo_txt = logo_font.render(_T("os.ipa"), True, CRT_BRIGHT)
    surface.blit(logo_txt, (logo_cx - logo_txt.get_width() // 2, logo_cy - logo_txt.get_height() // 2))
    # System info.
    info_lines = [
        "IPA OS v3.7.2 (State Computing Division)",
        "",
        "Operator:    operator",
        "Clearance:   Level 2 - Field Operations",
        "Machine:     IPA-WORKSTATION-12",
        "Location:    Route 12 Control Building",
        "",
        "CPU:         KRAP-8088 @ 4.77 MHz",
        "Memory:      640K conventional",
        "Storage:     240K (87% full)",
        "Network:     Acarizwork Modem 2400 baud",
        "",
        "Last boot:   03:12 - 35 minutes ago",
    ]
    ty = body_rect.y + 120
    term_font = pygame.font.SysFont("Consolas", 12)
    for line in info_lines:
        if not line:
            ty += 8
            continue
        col = CRT_BRIGHT if "IPA OS" in line else CRT_GREEN
        txt = term_font.render(line, True, col)
        surface.blit(txt, (body_rect.x + 20, ty))
        ty += 16


def _draw_logs_waveform(surface, body_rect, font, font_small):
    """Waveform visualizer at top + scrolling radio log below."""
    # ── Waveform visualizer (top third) ──
    wf_x = body_rect.x + 12
    wf_y = body_rect.y + 12
    wf_w = body_rect.w - 24
    wf_h = 80
    pygame.draw.rect(surface, (2, 12, 6), (wf_x, wf_y, wf_w, wf_h), border_radius=3)
    pygame.draw.rect(surface, CRT_DIM_GREEN, (wf_x, wf_y, wf_w, wf_h), 1, border_radius=3)
    # Center line.
    pygame.draw.line(surface, (10, 30, 18), (wf_x + 4, wf_y + wf_h // 2), (wf_x + wf_w - 4, wf_y + wf_h // 2), 1)
    # Bars.
    n_bars = len(_waveform_bars)
    bar_w = max(2, (wf_w - 8) // n_bars - 1)
    for i, val in enumerate(_waveform_bars):
        bh = max(2, int(val * (wf_h // 2 - 4)))
        bx = wf_x + 4 + i * (bar_w + 1)
        # Top half.
        pygame.draw.rect(surface, CRT_GREEN, (bx, wf_y + wf_h // 2 - bh, bar_w, bh))
        # Bottom half (mirror).
        pygame.draw.rect(surface, CRT_GREEN, (bx, wf_y + wf_h // 2, bar_w, bh))
    # Label (+ drawn diamond: "◆" as text is tofu on machines without the glyph).
    label_surf = font_small.render(_T("os.live_signal"), True, CRT_BRIGHT)
    lx, ly = wf_x + 18, wf_y + 4
    surface.blit(label_surf, (lx, ly))
    _dw, _dh = 7, 7
    _dcx, _dcy = wf_x + 11, ly + label_surf.get_height() // 2
    pygame.draw.polygon(surface, CRT_BRIGHT, [
        (_dcx, _dcy - _dh // 2), (_dcx + _dw // 2, _dcy),
        (_dcx, _dcy + _dh // 2), (_dcx - _dw // 2, _dcy),
    ])
    # Frequency readout (fake).
    freq = 2400 + int(_waveform_bars[20] * 200)
    surface.blit(font_small.render(_T("os.freq_hz", freq=freq), True, CRT_DIM_GREEN), (wf_x + wf_w - 60, wf_y + 4))

    # ── Radio log (bottom two-thirds) ──
    log_x = body_rect.x + 12
    log_y = wf_y + wf_h + 8
    log_w = body_rect.w - 24
    log_h = body_rect.h - wf_h - 60
    pygame.draw.rect(surface, (4, 12, 8), (log_x, log_y, log_w, log_h), border_radius=3)
    pygame.draw.rect(surface, CRT_DIM_GREEN, (log_x, log_y, log_w, log_h), 1, border_radius=3)
    # Header.
    surface.blit(font_small.render(_T("os.time_source_message"), True, CRT_DIM_GREEN),
                 (log_x + 12, log_y + 6))
    pygame.draw.line(surface, CRT_DIM_GREEN, (log_x + 8, log_y + 22), (log_x + log_w - 8, log_y + 22), 1)
    # Log entries - pull from STATE via _get_radio_log_lines().
    radio_lines = _get_radio_log_lines()
    if radio_lines is None:
        # Fallback static content.
        radio_lines = [
            ("SYSTEM", "Radio transmission logs (decoded):", CRT_GREEN),
            ("VASILE", "Balaceanu logistics. Not MAG.", CRT_GREEN),
            ("VASILE", "Hidden detonator! Run to shelter!", CRT_AMBER),
            ("SYSTEM", "Tanker detonation detected.", CRT_RED),
            ("VASILE", "[signal degraded]", CRT_DIM_GREEN),
            ("VASILE", "You made it. Control building.", CRT_GREEN),
            ("SYSTEM", "Evidence files recovered (3/3)", CRT_BRIGHT),
        ]
    term_font = pygame.font.SysFont("Consolas", 12)
    ty = log_y + 28
    # Fake timestamps.
    base_time = 342  # 03:42
    for i, (prefix, text, color) in enumerate(radio_lines):
        ts = base_time + i * 2
        ts_str = f"{ts // 60:02d}:{ts % 60:02d}"
        surface.blit(term_font.render(ts_str, True, CRT_DIM_GREEN), (log_x + 12, ty))
        surface.blit(term_font.render(prefix[:8], True, color), (log_x + 70, ty))
        # Truncate text if too long.
        max_text_w = log_w - 160
        display_text = text
        while term_font.size(display_text)[0] > max_text_w and len(display_text) > 3:
            display_text = display_text[:-1]
        if display_text != text:
            display_text += "..."
        surface.blit(term_font.render(display_text, True, color), (log_x + 140, ty))
        ty += 16
        if ty > log_y + log_h - 16:
            break
    # Signal quality footer.
    surface.blit(font_small.render(_T("os.signal_quality_degraded_comms_in"), True, CRT_AMBER),
                 (log_x + 12, log_y + log_h + 6))
