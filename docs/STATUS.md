# STATUS

Last updated: 2026-12-24. Branch `shorts/character-series` (local, not pushed): `383c12e` reconnect fix, also on `net/reconnect-after-tcp-close`, then `16192f2` Shorts kit and Alex. `main` is `cd9c1d2`.

## Recent work
- M6 finale: reaching Maru's gunship now plays the boarding in the yard with no cut, and the ending film draws that same yard (`src/missions/m6/yard_exit.py`, `yard3d.draw_finale`). The exfil run starts facing the route. Checked headless through the real loop; not yet watched live (`--dev-mission6-yard`, `--dev-mission6-heli`).
- M4 siege: early wave clears, supply drops, rebuilding in breaks, working molotovs, a fix for loyalists stuck shooting window frames, Vasile healing in breaks, softer allies in waves 1-2 (`src/missions/m4/`, `tests/unit/test_m4_molotov.py`, smoke `mission4_*`). Point-blank shots now land in every mission (`handle_shoot`, `Enemy._shoot`, `tests/unit/test_point_blank.py`). Late wave clears still pay; an idle player halves the squad's damage. Tuned with a bot only; needs a human playtest (`--dev-mission4-tower`).
- M3 vent escape is a staged 3D film now (`src/cutscenes/m3vent3d.py`, `tests/unit/test_m3_vent.py`); the 2D takes are the fallback. He takes a guard's K-9 in the kitchen, and the vent route now reaches Comms with it (`flow._start_comms_phase`). Not yet watched in a live playthrough.
- Better graphics (plan and log: `docs/plans/graphics-60fps.md`): lamp light, cold night shadows and edge light in every 3D scene, cutscene and arena (`src/engine3d/look.py`, `ACA_LOOK=0` = old picture, quality High/Ultra only); M8 flight and ridge sped up; new `tools/frame_check.py`; new setting Video > Frame Rate > SCREEN (default 60 FPS; blends M1-M6 top-down play, `src/core/smoothing.py`). Sheets: `previews/look_step*.png`.
- M3 Comms -> Archives is a staged 3D film too (`src/cutscenes/m3archives3d.py`, `tests/unit/test_m3_archives3d.py`): lift ride, lobby, atrium door windows; the live-map pan is the fallback. Lift doors added to the playable lobby (`wings3d` prop `lift`). Watch: `--dev-mission3-archives-cutscene`.
- M3 no longer drops to 2D between stages: fades hold the right 3D wing (`flow.land_transition`), and the chair break, K-9 pickup and Vostral vault are 3D films (`m3chair3d`, `m3k9pickup3d`, `m3vostral3d`). Not watched live. Still 2D: interrogation monitor POV (deliberate), M7 farm.
- `src/cutscenes/m6world3d.py`: `helicopter()` rotor-tip markers now sit on the blades.
- `tools/shorts_kit/episodes/volkov.py`, the van and other props in `sets.py`, `assets/voice/SHORTS/09_Volkov/Lines.txt`.
- Untracked voice takes in `assets/voice/{DEVLOOGG,SHORTS,_RETAKES}/`.

## Promo videos
- Devlog 01 and its Shorts are public. The newer cover is local only.
- "Meanwhile in Acaristan" Shorts 01-07 are local in `outputs/Meanwhile/`. Notes: `docs/DEVLOG_01_HANDOFF.md`.
- New Shorts are built on `tools/shorts_kit/` (see the top of the map). Episodes: `demo` (self-test), `alex` (Short 08), `volkov` (Short 09).
- Next: the character series, one character and one flaw each, narrated by the creator. Alex (Short 08, `episodes/alex.py`) is finished (`outputs/Meanwhile/Alex_08.zip`), with a timed score (`score.py`) and the shared outro (`outro.py`). Volkov (Short 09, "He Sold the Getaway Van") is finished too (`outputs/Meanwhile/Volkov_09.zip`), its code not committed yet. The next character is not chosen. Keep Volkov's death and Vasile's secret out of the Shorts.

## Open
- M8 finale: full human playthrough timing not checked.
- Last recorded smoke failures: `host_is_taught_how_to_host`, `radio_widget_headless`. Not re-run since.
- `python tools/sync_arch_map.py --check` reports STALE (run it without `--check` to refresh).

Older history: `docs/history/STATUS_LOG_to_2026-12-23.md` (~300 KB, grep only).
