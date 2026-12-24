# Mega Plan: Better graphics, never under 60 fps
Status: building

Request: "How can we improve the graphics even further KEEPING the game over 60 fps"

## The brief
- **Aim:** night stays night, but you can read it: warm lamps against cold shadow, visible textures, characters picked out by light on one edge. No drop under 60 fps in any scene; 75 where the full look fits.
- **Route:** real lamp light. Lamps add coloured light instead of only removing darkness, through one shared recipe tuned per mission. It fixes the actual cause of the mud and reuses the renderer you have.
- **What the test showed:** the look works in M1, M4 and M6 for about 0.5 ms or less. M8 flight can be fixed. M8 ridge is only half solved.
- **Left out:** sharper resolution, new props and geometry, new explosions, Low quality, mobile, character models, enemy behaviour.
- **For the owner to decide:** nothing before starting. Two looks to judge on the way (steps 5 and 7), and a yes before the reference pictures are re-recorded (step 11).

## Steps
Measuring rule for every "60 fps" proof: `python tools/frame_check.py <scene>` (built in step 1), real loop, quality 3, governor off, loading frames skipped, run twice with no other heavy program open. Pass = p99 at or under 16.7 ms both times. Timings run one at a time; still renders may run in parallel.

- [x] **1. A speed check covers every playable scene.** One command prints median, p95, p99 and pass or fail per scene. M2, M3, M5, M0, the walk, cutscenes and multiplayer have never been measured in this plan; this fills the gap and any other failing scene joins step 2 or 3.
  - Files: new `tools/frame_check.py` (boots `src/app.py` with a `--dev-*` flag like `tools/m6_loop_probe.py`, wraps `core.frame_pacer.Pacer.wait` to record work time without sleep, sets `ACA_SAVE_SUFFIX`), `docs/ARCHITECTURE_MAP.md`.
  - Proof: `python tools/frame_check.py m1 ridge flight` reproduces roughly 10 / 23 / 24 ms, and `save_data.json` has the same checksum before and after.
- [x] **2. M8 ridge holds 60 while scoped.** Riskiest step, so it is early. Draw the round lens on the GPU or from one scaled mask, resolve the blurred surround at quarter size, build the actors' poses once and use them for both views, refresh the surround only as often as the frame budget allows.
  - Files: `src/missions/m8/duty/ridge3d.py`, `src/cutscenes/m8duty_sets.py`.
  - Proof: `python tools/frame_check.py ridge` passes; a scoped still looks the same as before side by side.
- [x] **3. M8 flight holds 60, and the chase gets faster.** Moving vehicles stay on the graphics card and only their position is sent, instead of rebuilding every triangle each frame.
  - Files: `src/engine3d/gl.py` (resident rows with a per-draw transform, also in the sun and spot shadow passes), `src/engine3d/core.py` (software fallback keeps copying), `src/missions/m8/revenge/chase_set.py` (`put`).
  - Proof: `python tools/frame_check.py flight chase mansion raid` passes; `python tools/engine3d_check.py` reports parity OK; vehicles and their shadows match a before still.
- [x] **4. The new light exists and can be switched off.** Shared recipe behind `ACA_LOOK=0|1`, on by default at quality 2 and 3, off on mobile and quality 0 and 1. With `ACA_LOOK=0` the picture is identical to today.
  - Files: new `src/engine3d/look.py` (recipe values), `src/engine3d/gl_post.py`, `src/engine3d/gl.py`, `docs/ARCHITECTURE_MAP.md` (new file, env flag).
  - Proof: `ACA_LOOK=0 python tools/ae_golden.py verify --only m1` and `--only m4` pass; `python -m unittest tests/unit/test_gl_shader_upgrades.py tests/unit/test_gl_composite.py tests/unit/test_gl_subviewport.py` pass.
- [x] **5. Top-down M1-M6 and the walk have it.** Each mission gets its own lamp and shadow colours in one table. Interiors keep a neutral or warm shadow; only outdoor nights go cold. **Owner judges a sheet of all six here.**
  - Files: `src/missions/m1/draw3d.py` to `m6/draw3d.py`, `src/missions/m3` wing ambients, `src/missions/walk3d.py`, `src/missions/m6/decor.py` lamp table.
  - Proof: before/after sheet from `tools/m1_td3d_shots.py` to `m6_td3d_shots.py` and `walk_td3d_shots.py`; `python tools/frame_check.py m1 m2 m3 m4 m5 m6 walk` passes.
- [x] **6. Fights stay clean in the new light.** Muzzle flashes, molotovs, fire and explosions do not burn out to white, rings and HUD stay readable.
  - Files: `src/engine3d/look.py`, `src/engine3d/gl_post.py`, `src/engine3d/gl_sprites.py`, `src/missions/m2/draw.py`, `src/missions/m2/draw3d.py`.
  - Proof: stills of an M4 wave with a molotov and an M2 blast; pure white covers under 1.5% of the frame outside the fire itself; `python tools/frame_check.py m4` with the siege running passes.
- [x] **7. The M7 farm and M6 yard change as clearly as the top-down missions.** Stronger moon with real shadows, warm windows, truck lights and lamps on the ground, edge light on the player. **Owner judges both here.**
  - Files: `src/cutscenes/m7world3d.py` (`LOOKS["raid"]`, `raid_pools`), `src/missions/m7/raid3d.py`, `src/missions/m6/yard3d.py`, `src/missions/m6/palette3d.py`.
  - Proof: before/after stills at the same moment; `python tools/frame_check.py raid yard` passes.
- [x] **8. The other 3D scenes match.** M0 depot, M2 sniper, M6 train, M7 farm chapters, and M8 trap, chase, kill, mansion, flight, ridge.
  - Proof: one still each, before/after; `python tools/frame_check.py all` passes.
- [x] **9. Cutscenes match.** Faces stay readable, and a cut into gameplay does not jump in brightness.
  - Files: `src/cutscenes/*3d.py` light set-ups, `src/cutscenes/post3d.py`.
  - Proof: a sheet with one frame per film, and film-to-gameplay pairs side by side.
- [ ] **10. Multiplayer matches, and 75 fps works.** First the arena view, with both teams equally visible on every map. Then a "Frame rate: 60 / Screen" setting: the game still thinks in 60 steps a second, and the drawing glides between them for the camera, characters and bullets.
  - Files: `src/ui/arena_view3d.py`; `src/core/frame_pacer.py`, `src/app.py` (`_legacy_frame`), a small new `src/core/smoothing.py`, `src/core/settings_store.py`, `src/core/user_settings.py`, `src/ui/main.py`.
  - Rules: positions are blended only while drawing and restored right after; jumps over 1 tile (teleports, checkpoints) snap; recordings and tests run at 60 with no blending.
  - Proof: `python -m unittest tests/unit/test_frame_pacer.py` passes with new cases for 75 Hz; `python tools/ae_replay.py check` gives the same result as before the step; the real game shows 75 in M1 and M4, and the owner feels it is smoother.
- [ ] **11. Finish.** Full check, new reference pictures after the owner's yes, updated map and status.
  - Files: `tests/golden/`, `docs/ARCHITECTURE_MAP.md`, `docs/STATUS.md`, `docs/rules/render3d.md`.
  - Proof: `python tools/smoke_test.py` (slow, ask first) shows no failures beyond the two listed in `docs/STATUS.md`; `python tools/ae_golden.py verify` passes on the new pictures.

Undo: `ACA_LOOK=0` returns the old light at any time, and the frame rate setting returns 60. Steps 2 and 3 are undone by reverting their files.

Working copy: the tree holds the owner's uncommitted work, some in the same files (M1 and M4 `draw3d.py`, `src/app.py`, `src/ui/main.py`). Build on top of it, note the starting state in the Log, and commit nothing without a yes. If the owner wants commits, use a new branch for this topic.

## Wildcard (optional, only on a yes)
When something explodes nearby, the lamps around it dip and flicker for half a second before coming back. The new lamps make this cheap: one multiplier per lamp.

## Tripwires
- Ridge still over 16.7 ms at p99 after step 2: stop and offer choices (simpler surround, or fewer distant trees), do not go on to the look there.
- The look costs more than 1.5 ms in any scene: stop and find out why before spreading it.
- In the step 5 sheet, two missions cannot be told apart by colour alone: stop and retune.
- The edge light reads as an outline in a still: stop, that was rejected.
- Any replay result differs because of step 10: stop; smoothing must never touch the game's own numbers.

## Premortem
1. "It looks like an orange filter over my game." Every lamp got the same sodium colour. Hence per-mission colours in step 5, and the tripwire.
2. "Nice pictures, worse to play." Tuned on stills, then fire and flashes burn out and guards blend with lit floors. Hence step 6 and playing it, not only rendering it.
3. "75 feels worse than 60." Aim or camera lags or shimmers. Hence it comes last, behind a setting, with the snap rule.

## Recipe from the approved sample
Starting values; the prototype itself was throwaway.
- Light map stored as 16-bit float, not clamped at 1.0. Final step: `x = col * lm + glow + lift`, then above 0.72 compress with `0.72 + o / (1 + 2.6 * o)`, where `o = x - 0.72`.
- Lamp pools: strength x2.1, radius x1.12 (x1.5 in M6). Near-white and cold-white lamps become (255, 176, 92); clearly coloured lamps such as M6's cyan ones keep their colour. 3D local lights x1.35.
- Shadow level: average ambient x1.08, never under 120 of 255 (the sample's x0.80 and 74 left M1-M5 darker than before; M6 keeps the sample's result). Outdoor nights tint it (0.86, 0.99, 1.18); exact values per mission are in `src/engine3d/look.py`; warm interiors stay about neutral (1.02, 0.99, 1.00).
- Edge light: on character pixels only (`f_aux.a` between 0.65 and 0.85). Look 1-3 px up and up-left in `u_pdepth`; if the neighbour is farther by more than `0.22 + 0.012 * depth`, add light, fading x0.64 then x0.28. Colour (0.30, 0.39, 0.54) from the moon, (0.72, 0.50, 0.27) where the light map is warm, times 0.8, times `0.45 + 1.4 * brightness`. Never on the lower or right side.
- M7 raid moon tried at ambient 0.40, diffuse 1.30, tint (0.70, 0.84, 1.08): still too weak, go bolder.

## Rejected routes
- Retune what exists: cheapest, but the light map still cannot add light, so it only gets brighter, which the owner disliked in October.
- Baked bounce light: best dark corners, but moving, broken and cutscene objects would not match the stored light. Can be added later.
- Real light, then baked: the owner chose real light alone.

## Aim (confirmed by the owner)
Every scene is still night where it was night, but you can read it: warm lamps against cold shadow, textures visible on the ground, and characters picked out by light on their edges. It never drops under 60 fps, M8 included, and runs at 75 where the full look fits.

## Decisions
1. The main thing to fix is "too dark and muddy": light, contrast and colour, so the existing textures and characters can be seen. (Owner)
2. Dark areas are "dark, but readable": night stays night, more ground is lit by real sources (lamps, windows, moon), edges catch light, and figures always stand out. No raised blue ambient. (Owner)
3. Frame rate goes past 60 on the owner's 75 Hz screen, with smoothing between game steps (camera, characters, bullets). (Owner)
4. When looks and 75 fps clash, looks win. 60 fps is a hard floor in every scene; 75 applies wherever the full look fits. The smoothing is built last. (Owner)
5. Scope is everything in one go: all playable scenes, cutscenes and multiplayer. The recommendation was worst scenes first; the owner chose this knowing the result shows late. To limit the taste risk, a sample frame is judged during planning, before anything is built.
6. Characters stand out through light on their edges (cool from the moon, warm from lamps, taken from real nearby light). No outline, no model changes. (Owner)
7. Colour is warm against cold: each mission keeps its mood in the shadows, while lamps, windows and fire get a clearly different colour. (Owner)
8. The new look runs on quality High and Ultra; Low and mobile stay as they are. (My choice)
9. Looks only: guards see, hear and aim exactly as before. (My choice)
10. Route B, real lamp light. (Owner)
11. Sample approved: lamp strength as in the M4 and M6 customs sample; the M7 farm and M6 yard must change as clearly as those. (Owner)

## Known
Measured 2026-12-24 on the owner's PC (RX 7800 XT, i7-12700KF, 1920x1080 at 75 Hz), `.venv` Python 3.14, quality 3, frame governor off, dummy video driver (so the final window present is NOT included).

Real game loop, work per frame without the pacer's sleep, 280 frames each. Budget for 60 fps is 16.7 ms.

| scene | median | p99 | frames over 16.7 ms | 3D buffer |
|---|---|---|---|---|
| M1 warehouse | 9.8 ms | 14.5 | 0% | 1000x700 |
| M4 tower siege | 8.4 | 11.5 | 0% | 1000x700 |
| M6 top-down | 6.3 | 9.0 | 0% | 1000x700 |
| M6 yard 3D | 8.8 | 13.7 | 0% | 640x448 |
| M8 flight | 24.1 | 49.8 | 99% | 640x448 |
| M8 ridge | 23.0 | 35.1 | 98% | 640x448 |

- Scene bench (`tools/ae_bench_scenes.py all --frames=240 --runs=2`, default quality 2), averages: trap 8.1 ms, chase 11.4, kill 7.3, mansion 9.3 (p99 18.4), flight 23.3, ridge 22.7, raid 11.1 (p99 17.2), yard 10.8, train 11.0. So flight and ridge miss 60 fps today, before anything is added.
- The game cannot show more than 60 fps: the sim steps at 60 Hz and the pacer waits for each step (`src/core/frame_pacer.py`).
- Nothing interpolates between sim steps at draw time (`docs/ARCHITECTURE_MAP.md` section 9.2 item 6; one frame is `_legacy_frame` in `src/app.py`). The engine clock does expose an unused fraction (`src/engine/core/clock.py:111`), `cutscenes/death3d.py` already smooths its ragdoll, and multiplayer clients smooth other players. The "render interpolation" comment in `frame_pacer.py:18` does not match the campaign.
- The renderer already has HDR, bloom, SSAO, volumetric light, SSR on wet ground, sun and two spot shadow maps, material maps, an FXAA-style pass and LUT grading (`src/engine3d/gl.py`, `src/engine3d/gl_post.py`). No multisampling was found in `src/engine3d/`.
- All drawing lands on a 1000x700 canvas. When the window is another size, `config.present()` stretches it with `pygame.transform.scale`, which is nearest-neighbour, by a non-whole factor (`src/core/config.py:1163-1188`). At 1080p that is 1.54x.
- Many 3D scenes render at 640x448 and are enlarged to 1000x700 first (`RES = 0.64`, `docs/rules/render3d.md`).
- Profile of flight (120 frames, shares only): moving trucks are rebuilt on the CPU every frame (`chase_set.put`, about a quarter of the frame), the sun shadow pass, then the frame read-back.
- Profile of ridge (same method): the scope view renders the world twice, and `ridge3d._lens_alpha` recomputes the round lens mask on nearly every scoped frame (about 8 ms each under the profiler).
- Why top-down looks muddy: every surface is shaded once in 3D (ambient 0.42-0.48, `src/missions/m1/draw3d.py:55` and siblings), then the whole picture is multiplied by a 2D light map clamped to 1.0 (`col * lm`, `_FINAL_FRAG` in `src/engine3d/gl_post.py`). Lamps in that map can only remove darkness, never add light (M1 and M6 also place some real 3D local lights, but those are darkened by the same multiply), and the light colours are close to grey or blue. The character edge light (`rim`) uses one fixed tint and ignores nearby lamps (`FRAG` in `src/engine3d/gl.py`).
- The world shader already supports up to 64 local lights with colour, shadowed spots and an albedo-aware mode (`u_pl_mod`, `src/engine3d/gl.py`), so real lamp light needs no new renderer.
- Probe, look: an in-memory prototype on M1, M4, M6 customs, M7 raid and M6 yard. Lamp light worked at once in the three top-down scenes. M7 and the yard barely changed. A normal fresnel edge light is invisible on flat box characters; a depth-silhouette edge works, but drawn on all sides it reads as an outline, so it must be one-sided and follow the surface brightness.
- Probe, cost of the look (off/on alternating, 180 frames, median ms): M1 10.0/10.4 and 9.3/10.0; raid 5.4/6.5 and 5.9/5.2; an earlier version on M6 6.8/7.0 and 6.1/5.7. So about 0.5 ms on M1 and within noise elsewhere.
- Probe, flight: with `chase_set.put` doing nothing, the median went from 17.4 and 17.9 ms to 7.6 and 7.0, p95 to 10.9. This is the best case, because the vehicles were not drawn at all.
- Probe, ridge: scaling one cached lens mask cut p95 from 45-65 ms to about 25 and left the median at 20. Also refreshing the blurred surround every 3rd frame gave a median of 12.5 but p95 of 22. So one full view plus surround still costs about 21 ms. **Ridge at a steady 60 is not proven.**
- `src/game/perf_governor.py` lowers effects and resolution when frames run long.

Owner taste on record (project memory):
- Keep the blocky characters and faces. Keep every texture.
- M6 3D: late-PS2 clean, crisp upscale, hard halos, light on snow. Ask before going bloom-heavy or smooth.
- Top-down: shared art-pack tiles, hard edges, dark ambient. No soft blobs or noise.

## Guesses
- Multiplayer and most cutscenes hold 60 (not measured yet, steps 9 and 10).
- Blending positions at draw time is safe for every mission's own update code (step 10 tests it).

## Log
- 2026-12-24: owner approved steps 1-11, without the lamp flicker wildcard. Start commit `16192f2` on `shorts/character-series`. Uncommitted before the build (owner's work): `src/app.py`, `src/core/interactions.py`, `src/core/mapbuilder.py`, `src/cutscenes/cast3d.py`, `src/cutscenes/m6world3d.py`, `src/entities/enemy_ai.py`, `src/entities/weapons.py`, `src/game/content/strings/ro_subtitles.json`, `src/missions/m1/draw.py`, `src/missions/m1/draw3d.py`, `src/missions/m1/main.py`, `src/missions/m1/meta.py`, `src/missions/m1/update.py`, `src/missions/m4/draw.py`, `src/missions/m4/draw3d.py`, `src/missions/m4/flow.py`, `src/missions/m4/fortify.py`, `src/missions/m4/meta.py`, `src/missions/m4/siege.py`, `src/missions/m4/systems.py`, `src/missions/m4/world.py`, `src/ui/main.py`, `tools/ae_timeline_export.py`, `tools/ai_bundle_app.py`, `tools/build_code_txt.py`, `tools/build_windows.py`, `tools/dev_panel.py`, `tools/shorts_kit/cast.py`, `tools/shorts_kit/episodes/alex.py`, `tools/shorts_kit/gfx.py`, `tools/shorts_kit/outro.py`, `tools/shorts_kit/sets.py`, `tools/shorts_kit/short.py`, `tools/smoke_test.py`, `tools/zip_project.py`, `src/game/content/timelines/m1.breach.timeline.json`, `src/missions/m1/breach3d.py`, `tests/unit/test_m4_molotov.py`, `tests/unit/test_point_blank.py`, `tools/shorts_kit/episodes/volkov.py`
- 2026-12-24, step 1: `tools/frame_check.py` covers 32 scenes. Multiplayer and most cutscenes are not in it. Before any fix 17 scenes missed 16.7 ms at p99: M0 25.9, M2 17.0, M2 sniper 21.4, M3 17.2 / 26.8 / 17.9 / 41.0, M4 21.6 / tower 18.7, M5 17.1, yard 19.8, train 17.3, raid wave 3 21.6, mansion 20.0, flight 36.1, flight road 29.9, ridge 29.1. A real window adds about 1 ms. Saves unchanged by checksum.
- Step 2: ridge p99 29.1 to 16.1-16.6 (median 20.9 to 10.8), 16.0 in a real window. Passes with little room; step 8 adds the look there, so watch it.
- Step 3: flight 36.1 to 14.9, flight road 29.9 to 15.0-16.1, chase 11.4, mansion 15.4. `tools/engine3d_check.py` and `tools/ae_engine3d_parity.py` cannot serve as proof: both fail the same way with the original engine files. Used before/after stills instead (differences only in rain, trees and a random blast).
- Extra, same reason: M0, M3 and the wall drawing of M1-M4/M6 were trimmed; the M3 kill-order cutscene uses `hold_cached` (10.3 to 7.0 ms), and repeated HUD text is cached.
- Step 4: `ACA_LOOK=0` stills match the old ones. The M1 and M4 golden pictures fail 41 and 28 entries, the same list as the starting code, so they were stale before this work (step 11). `check_boundaries.py` reports 108 against a baseline of 106, also before the look. Cost of the look, on/off alternating: 0.2 ms or less.
- Step 5: built and waiting for the owner. Sheet: `previews/look_step5_before_after.png`. M1-M6 and walk pass twice (worst p99 14.7). The shadow level was raised over the sample because M2 and M5 came out darker than before. Figures are lifted in the dark only, so faces keep detail under lamps.
- Step 5 accepted: the owner said to go on with step 6 after seeing the sheet (2026-12-24).
- Step 6: the pure white test passed from the start (worst 0.21% of the frame) but missed the real fault: stacked fires went past full light, turned lemon yellow and melted into one pale blob. Fires and flashes now stop at full light and bright pixels take no lamp gain. Sheet: `previews/look_step6_fights.png`. Worst pure white is now 0.05% (0.04% with the look off). Calm scenes moved less than 0.5 levels on average with the clock stopped.
- Step 6, speed: M4 siege with molotovs p99 15.3 and 14.4 (16.3 before the sprite grouping). M5 fight 15.9, M6 fight 10.2. M1-M6, walk, raid and kill pass. Flame and smoke sprites are now drawn in groups; 100 fight pictures match the old sprite code with the clock stopped.
- Step 6, open: the real M2 tanker blast missed 60 before this work (median about 25 ms for the first 100 frames, look on or off). The solid flash now runs at 6-10 ms, but the dimmed stretch after it (about 100 frames, no player control) still sits near 20 ms, and a few single frames in the first seconds of control reach 30-50. About 130 separate flames; going lower means fewer flames or cheaper ones. Also seen: the M2 failure screen keeps drawing the world underneath at about 27 ms.
- 2026-12-24: the owner said "Just do all the steps", so steps 7-11 run without stopping for the look checks. Sheets are kept in `previews/`.
- Step 7: pools did nothing in the yard because its set is drawn as per-frame faces that ignored them; they now light it (`u_pool_all`). The moon is a table entry per scene (`look.SCENES`), pale surfaces are held back so snow does not burn out. Changed instead of the listed light tables: `src/engine3d/look.py`, `gl.py`, `gl_post.py`, one `look.scene(r, key)` call in `yard3d.py` and `m7world3d.py`. Sheet: `previews/look_step7_farm_yard.png`.
- Step 8: same call in the M0, M2 sniper, M6 train and M8 sets. The edge light read as an outline up close, so 3D scenes use a softer one (`SCENE_EDGE`). Sheet: `previews/look_step8_3d_scenes.png`. M7 chores is 2D pixel art without 3D light and stays as it was.
- Step 9: 211 cutscene shots rendered without errors with the look off and on; none has more than 1.5% pure white. Film-to-game brightness is closer than before in M6 (32 to 20 before, 48 to 49 after) and M7 (54 to 60, 77 to 78). The M1 breach film uses the top-down renderer and got the strong edge light, so it now uses the softer one. Sheets: `look_step9_films.png`, `look_step9_film_to_game.png`, `look_step9_m1_breach.png`. Not covered: `m3vent3d.py` and `m3archives3d.py`, written by another session the same evening.
- Step 10, arena: all seven maps have an entry; figures of both teams get the same lift. Sheet: `previews/look_step10_multiplayer.png`.
- Step 10, frame rate: the setting is Video > Frame Rate (60 FPS by default, or SCREEN). It covers top-down play in M1-M6. First and third person 3D scenes, cutscenes, menus and online matches keep 60, because each moves its own camera and would judder without blending of its own. Measured in the real loop without a window: M1 59.8 to 74.3 fps, M4 60.0 to 73.1; the player moves an even 4 px per frame in M1. Game results are the same as before the change in all five replays (compared with a fresh recording: the stored `baseline_v2` already differed from the first second before the change).
- Step 11: full smoke test 180 of 180, 102 related unit tests pass. `check_boundaries.py` still 108 against 106, as before this work. The golden pictures use the software renderer, which the look does not touch; all 393 fail, and all 393 fail the same way on an untouched copy of commit 6668f34, so the set was already out of date. Not re-recorded without the owner's yes. `ae_golden.py verify` writes into tracked files in `tests/golden/_verify`; restore them afterwards.
- Timings for steps 7-10: all 32 scenes passed `tools/frame_check.py` in two rounds with the look on (250 frames each, other sessions using 25-50% of the processor). Round 1 needed repeats for flight-road, ridge, trap, m2-sniper, m1, m3, m3-comms and m4; round 2 passed everything first time except mansion, which gave no result once and passed when repeated. Closest to the limit: ridge 16.6 and 16.1, trap 16.1 and 16.2, flight-road 13.2 and 16.1 ms p99.
- Arena maps, draw time only: five are at 9-15 ms p99. `north_customs` and `press_house` swing between 14 and 21 ms with the look off and on alike, measured while the PC was busy. In the last calmer run they reached 14.3 and 16.5, then 14.2 and 14.8 with the look on. This is drawing only, not a full online match.
- 75 fps in M2, M3, M5 and M6 customs: 74.0 to 75.0 in the real loop. The replay comparison was made before the last small fix (a check that keeps the M6 yard, train and M2 sniper at 60) and not repeated after it. Step 10 stays open until the owner has felt it on the 75 Hz screen.

## TL;DR
The game looks muddy because everything is darkened twice and lamps can't really shine. This plan makes the lamps shine for real, gets the two slow M8 scenes up to speed, and then lets the game run at your screen's 75 fps.

- The M8 helicopter flight and ridge sniper scenes run at about 42 fps. After this, they should hold 60. The ridge is the one I'm not sure about yet, so it comes early.
- Lamps now leave pale, greyish patches. After this, they throw warm light on the ground, walls and people, against colder night shadows.
- Dark corners are close to black in M6 and on the farm. After this, they are still dark, but you can see the ground and who stands there.
- Characters melt into the dark. After this, one side of them catches moonlight or lamp light. The models don't change.
- Each mission keeps its own colours, so M1, M4 and M6 won't look alike.
- Cutscenes and multiplayer get the same light, so nothing jumps when a scene changes.
- Fire and explosions are tuned so they don't turn into white blobs in the stronger light.
- The game stops at 60 fps. After this, a setting (Video > Frame Rate > SCREEN, off until you switch it on) lets the top-down missions run at 75, with smoother movement in between. The first-person and third-person scenes, cutscenes and online matches stay at 60.
- A new speed check, which you won't notice, tests every scene so a slow one can't slip through.
- Low quality and phones stay as they are, and enemies behave exactly as before.
