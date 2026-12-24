# Call of Acaristan

Pygame game with its own engine. Run from the repo root: `python acaristan.py` (launcher, adds `src/` to `sys.path`, imports `src/app.py`).

## Working rules
- Read the module you edit and its package `__init__.py` first.
- `docs/ARCHITECTURE_MAP.md` lists exact files per task (section 6), call chains (4), gotchas (7) and env flags (11). It is ~390 KB: grep it or read one section, never the whole file.
- Mandatory: when a change adds, moves or deletes files, or alters call chains, entry points, gates, weapon IDs or env flags, update the map in the same change. If nothing it describes changed, say so.
- Checks: `python -m compileall -q src/<pkg>` plus one targeted check, `python tools/smoke_test.py --only <area>` or the matching `python -m unittest tests/unit/test_<x>.py`. The full `smoke_test.py` and `ae_ci.py` are slow: ask before running them.
- Touched `src/engine/` or cross-package imports: `python tools/check_boundaries.py`. Changed an engine public name: `python tools/ae_api_snapshot.py record` and commit `tests/api/engine_api.json`.
- Text files are LF, UTF-8, no BOM (`.bat`/`.ps1` stay CRLF). After scripted edits: `python tools/ae_normalize.py --changed`.
- `Loaded optional sound ...` and `no fast renderer` on import are normal log noise.

## Code contracts
- `src/engine/` is pure: it never imports game code and has no import-time side effects. Game-side adapters live in `src/game/`.
- Package `__init__.py` files for `missions.m1`-`m8`, `ui` and `cutscenes` are re-export facades. Put logic in the part modules.
- Facade order is load order. Parts top-level-import earlier parts only; later parts go in function-level imports marked `# lazy:`.
- Globals rebound after import have one owner module. Read them as `import <owner> as _o; _o.name`, never `from <owner> import name`, and never rebind them through a facade.
- Gameplay, UI and draw code read time from `engine.core.now_ms()/now_s()`, never `pygame.time.get_ticks()` or `time.time()`. Saves, net and profiling use OS clocks.
- Legacy tables, 2D paths and procedural renderers behind `ACA_*` flags (e.g. `ACA_*_SRC=legacy`, `ACA_TD_2D=1`) are live fallbacks, not dead code.

## Read before editing that area
- 2D maps and spawns: `docs/rules/maps.md`
- 3D renderer, M6 frame budget: `docs/rules/render3d.md`
- Sprites, portraits, radio UI: `docs/rules/sprites.md`
- Dialogue, story, voice lines: `docs/rules/story.md`

## Layout
- `src/engine/` kernels, `src/engine3d/` 3D renderer, `src/game/` adapters, authored data (`content/`) and mission art (`art/`; `src/art/m5` is only a shim).
- `src/missions/m0`-`m8`, `arena.py` (multiplayer), `src/cutscenes/`, `src/entities/`, `src/ui/`, `src/audio/`, `src/net/`, `src/fx/`, `src/mobile/`, `src/core/` (legacy runtime, `STATE`).
- `tools/` gates, renders and builds; `tests/`; `assets/`; `docs/` (plans are point-in-time, the shipped game wins).
- Skip: `build/`, `dist/`, `previews/`, `shots/`, `_shots/`, `outputs/`, `crash_reports/`, `trailers/`, `.venv/`, dot-folders of other agents, and root logs and zips.

## Looking things up
- Who calls X, what depends on Y: `graphify query "<q>" --graph src/graphify-out/graph.json`. Exact strings: grep.
- Resuming earlier work: `docs/STATUS.md`. Keep it under 500 words and replace old state instead of appending.
- Past mistakes and preferences: grep `docs/LESSONS.md`. Old bug causes and fixes: grep `docs/history/buglog.json`.
