## Map authoring contract (post-MapBuilder)
- Runtime stays `list[str]` (one char per TILE_SIZE tile). Never change the runtime type: collision, MiniMap, camera clamp, bullets, A* all depend on it.
- Author via `src/core/mapbuilder.py` (`MapBuilder`: `room/rect/h_wall/v_wall/block/with_spawns/to_strings/validate`). `core/mapbuilder.py` must stay dependency-free (no pygame, no game imports) so `missions.*` can import it without cycles.
- Split layers: `M*_STRUCTURE_MAP` (collision/visuals only: C/W/D/./B...) built by `_build_*_structure()`, plus `M*_SPAWNS` as `[(char, col, row)]` (P/E/K/V/N/X...). Bake with `_builder.with_spawns(M*_SPAWNS).to_strings()` into the legacy public name (`mission1_map`, `MISSION2_MAP`, ...). Consumers keep reading the baked name untouched.
- Validate: `MapBuilder.validate()` must return `[]` (sealed shell, rectangular, known tiles). Spawns sit on floor, never inside walls. Door rows are gameplay logic (e.g. M1 `is_bay row==19`, `is_gate row==15` in `m1/main.py`) — if you move a door row, update the consumer too.
- `src/core/level_editor.py` saves to `maps/*.map` but nothing loads it at runtime. Do not wire it as a loader without adding the load path + validation + a smoke check.
- Map changes: prove byte-identical output (diff the baked `list[str]` row by row against the legacy literal) before deleting the old literal.
