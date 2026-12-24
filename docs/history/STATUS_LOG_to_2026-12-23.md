---
description: session handoff, regenerate with /handoff when a quest finishes
budget_tokens: 1000
---
# STATUS — first-try

Short 07 One Line of Python revision 3 (38.6s visual-fix pass) is local in outputs/Meanwhile/07_Python/, with revision 2 in work/v2/. It also fixed detached rotor-tip markers in src/cutscenes/m6world3d.py::helicopter. No publishing.

Short 06 Graphics to Low revision 4 (37.6s pacing edit) is local in outputs/Meanwhile/06_Degradation/. See docs/DEVLOG_01_HANDOFF.md and docs/ARCHITECTURE_MAP.md. No publishing or game changes.

Short 05 uses outputs/Meanwhile/05_Realism/work/realism.py, takes.py, mix5.py and delivery.py. Local production, no publication. The driving test is a sketch.

Devlog 01 local English title and 5 MONTHS cover rebuilt by outputs/devlog_01/work/cover_v3.py --package. The previous package is in work/cover_sebi/. No live edits. The current cover features Biribel alone. work/cover_with_sebi.py preserves the prior composition.

**Short 04 · Where Do Reloaded Magazines Go? — COMPLETE & VERIFIED (2026-12-23, local only)** — Delivered full 1080×1920 @ 30 fps ModernGL production under `outputs/Meanwhile/04_Magazines/` (`Magazines.mp4`, `Cover.jpg`, `Magazines.{en,ro}.srt`, `Title.{txt,ro.txt}`, `Description.{txt,ro.txt}`) and 8-file upload package `outputs/Meanwhile/Magazines_04.zip` (75.75 MB, `testzip()` OK). Scripts preserved in `outputs/Meanwhile/04_Magazines/work/`: `kit.py`, `sets_surface.py`, `sets_facility.py`, `soundtrack.py`, `captions.py`, `scenes.py`, `magazines.py`, `delivery.py`, `preview_sets.py`, `thumb.py`. Natural mic sound preserved from `assets/voice/SHORTS/04_Magazines/{01..10.m4a,11.wav}` (zero denoising/gating/hum filtering). Verified: 810 frames (`27.00 s` H.264 bt709 + Stereo AAC), 22 cues/track (EN+RO via FFmpeg), peak `-1.49 dBFS` / RMS `-15.74 dBFS`, dead-silence pre-click RMS `0.0000` -> click peak `0.508`, seamless loop seam MAE `8.24` (smoother than Frame 0->1 step `9.86`), and visual QC of `Motion_Proofs.jpg`, `Review0.jpg`, `Review1.jpg`, `Cover.jpg` (Variant A `29 / 30`; Variant B `STOP RELOADING` preserved in `work/thumb_B_stop_reloading.jpg`). No game runtime changes; no publication.

**M8 Duty helipad VIP helicopter fix (2026-12-22)** — Fixed Sebastian Retardovici clipping through the closed helicopter hull/roof/belly during the in-game M8 Duty terrace fight (`src/missions/m8/duty/mansion3d.py`): removed the clipped `_w.actor("retardovici", ...)` draw from `MansionScene._draw_heli()` so the terrace VIP helicopter stays cleanly closed (and beacons follow pitch/roll on liftoff). Added `test_helipad_vip_helicopter_closed_without_clipped_actor` in `tests/unit/test_m8_duty_mansion.py`.

Loading Screens now has an animated sunrise at 13.97–15.87 seconds. The city cut before this change is in outputs/Meanwhile/03_Loading/work/v2/. The original audio is unchanged.

Local itch.io HTML and preview are in outputs/itch_io/Description.txt and Preview.html. Original Markdown preserved. No live edits.

Enemy POV revision 2 uses one Biribel trajectory, a lit loading dock, a new training film, animated coffee and a revised mix. See outputs/Meanwhile/02_Enemy/work/enemy.py. First cut archived under work/v1/. No upload.

George revision 2 uses shoulder-linked grips, a new wake-up, a larger mug and separate waves. The original is archived in work/first_cut/. Local delivery paths are unchanged.

Loading Screens revision 2 places the work site in a city with moving traffic and a skyline visible from the ladder and helicopter shots. Local output in outputs/Meanwhile/03_Loading/. The first cut is in work/v1/. See docs/DEVLOG_01_HANDOFF.md for playback and cover timing. No upload.

George delivery passed compilation and its media checks. The repository fast smoke run still reports the existing host_is_taught_how_to_host and radio_widget_headless failures. No game code changed.

**Devlog 01 storage** — In outputs/devlog_01/, Watch.html omits the retired cumulative MP4s ending at Parts 2 through 6. Individual chapters, Parts 1–9 and 1–10, all source media and archived versions under work/ remain. Local WAV files use transparent NTFS compression.

> Three promotional Shorts in outputs/devlog_01/YouTube/Shorts/ and Devlog_01_Shorts.zip. See docs/DEVLOG_01_HANDOFF.md for engine covers at 0.10 s, English and Romanian copy and captions.

> Romanian timed subtitles and metadata for the confirmed 10:06 cut are in outputs/devlog_01/YouTube/ro/ and Devlog_01_RO.zip. Both subtitle formats decoded with all 262 timings intact.

> Devlog 01 and its Shorts are public per creator screenshots. The new IN PYTHON?! cover is LOCAL ONLY per creator request. Use work/cover_v2.py --package to rebuild YouTube/Thumbnail.jpg and Devlog_01_YouTube.zip. work/cover_original/ holds the prior IT WAS 2D materials.

> Part 10 now includes Volkov’s delivery, the rebuilt miniature street chase, warehouse, train and action shots. Review outputs/devlog_01/Devlog_01_Montage.mp4 (42.80s) and Devlog_01_Montage_compare.jpg. Keep work/before_montage_revision/. Use work/ten_cinema.py opening action, ten_recut.py and ten_verify.py for revisions. Running the old ten_finish.py main reverts the montage.

> Devlog 01 complete locally through Part 10, 2026-12-21. See docs/DEVLOG_01_HANDOFF.md and outputs/devlog_01/Watch.html. Takes 151–163 and 165–172, 33.70-second montage and warehouse Special Thanks. Verified 18,194 frames, 262 cues and 10:06.47. Use work/join10.txt and work/all10.wav for revisions. Preserve Voice/Natural/, the original mic sound, prior exports and backups. No release claim, uploads or game edits.

> M7 ending-choice flashback convergence, 2026-12-16. Added Henry-Stickmin-style choice & campaign flashback convergence animations for both endings (Duty: HEAD OF STATE, Revenge: OLD FRIENDS) right after locking the M7 KR-7 radio channel, plus cross-mission choice persistence (`STATE.campaign_choices` + `save_system.record_campaign_choice`/`get_campaign_choices`). New files: `src/cutscenes/m7flashback.py`, `src/game/content/timelines/m7.outro_{duty,revenge}.timeline.json`, `tests/unit/test_m7_flashback.py`. Verified: `compileall`, LF check, `ae_timeline_check` (40 OK), `check_boundaries` (0 engine violations, W1 unchanged at 108), 5/5 unit tests, and 12-frame visual preview across all 5 phases for both routes. Dev jumps: `--dev-mission7-outro-duty` / `--dev-mission7-outro-revenge`.
>
> M8 finale, 2026-12-16. Both routes use new staging and seven OST arrangements. See the M8 notes at the top of docs/ARCHITECTURE_MAP.md, tools/m8_scene_bench.py, and tests/unit/test_m8_direction.py. Full human playthrough timing remains open. W1 is 108 versus 106 in this working tree, with no new shared-to-mission edges from this change.
>
> M0 Depot 114 full 3D stealth-horror rebuild + canon/horror/gore overhaul, 2026-12-19. Replaced sci-fi Vostral canister plot hole with canon Y-6 medical-freight cover hiding blank service-record ledgers & Guard medal blanks (`VO_470`/`VO_471`/`VO_456` verbatim; zero `"BATCH 00"` / canister / `"WITNESS DOWN"`). New `src/missions/m0/depot_audio.py` (`M0HorrorAudio`/`get_audio()`, 18 deterministic stereo cues, 375 ms dummy `warm()`, `drone` trimmed to 0.29 for OST headroom); bespoke Horror OST `assets/music/ost/21_depot_114.mp3` (from `tools/m0_ost.py`, 160 s D Phrygian/Locrian 66 BPM seamless loop) wired in `src/core/score.py` (`CALM["MISSION0"]` & `TENSE["MISSION0"]`); updated `depot_world.py` (canon Crate 114 w/ lockbox/medals/blood-soaked ledgers/amber clip lamp, 2 slumped butchered corpses, arterial pools/bootprints/wall splatters/handprints/ceiling hooks, `LAMP_PROFILES`, `SCARE_ANCHORS`, `HIDE_SPOTS`, `GORE_DRIP_ANCHORS` [6 emitters]), `depot_ai.py` (sparse 2-guard + panicked bay guard, stealth crouch+light-OFF cones, un-killable repellable Witness via `apply_witness_damage`/`spawn_shadow_glimpse` + `scene._ai_events`), `depot3d.py` & `__init__.py` (`HP_REGEN=0.0`, K-9 `15/15` cap 45, Fallow 12 `2/2` cap 8, Molotov `1`, 34° `10.6`/`12.2` + 52° `2.2`/`2.6` flashlight battery/dynamo/sputter/cutout, single 8.5 s `_TWIST_LINES` card w/ 1.2 s fade + `TOAST_HOLD_S=4.0`, `DecalPool(640)`/`ParticlePool(1536)`, `_blood_spray`/guard pools/Witness drip trail/screen gore `4.6s`, `GORE_DRIP_ANCHORS` drips, dark Soviet crimson strobe `1.45*p_k`, bloody charcoal-robed Witness via real `spec3d` keys, dread camera/vignette/VHS tear, non-emissive medkit cross, VHS briefing fade), `outro3d.py` (canon Y-6 dossier, organic blood pools/handprints/drag trail/soaked sheets + charcoal Witness doorway blackout vanish, cold dawn VHS erase), M0 JSONs (`b1..b4`, cold-blue timeline/sets, lethal/fragile `enemy_types.json`), `core/mission_meta.py` (`NO WITNESS RECORDED`, `ARCHIVE // REEL 00`), and `ui/mission_complete.py` (`MISSION0` Y-6 ledger debrief). Verified: `compileall`, LF/UTF-8 no-BOM, `ae_dialogue/timeline/level/set3d/text_check` OK, `test_anim_props`/`test_render3d_p11`/`test_mission_complete_ui` OK, headless playthrough + single 8.5s card + gore decals/pools/screen splatter + scarcity + battery + Witness repel + audio + GL `cpu_sprites==0` + Software fallback + inspected 1000x700 PNGs OK. Pre-existing unchanged: `ae_mission0_check` `ENGINE_TREE_SHA` mismatch (unrelated dirty engine tree; zero `src/engine/**` or `voice_manifest.py` edits here).

> Read this FIRST when resuming. Last updated: 2026-12-19

**LATEST (2026-12-12): 100% Pure Direct P2P UDP Gameplay (<20 ms) + ReliableUdpChannel + Honest Host Reachability & Pinggy Fallback** - files: NEW `src/net/rudp.py`, `src/net/{portmap,tcp_tunnel,udp_punch,udp_transport,protocol,match}.py`, `src/ui/{match_screen,multiplayer_style}.py`, `tools/test_tcp_tunnel.py`, `docs/ARCHITECTURE_MAP.md`. Fixed both multiplayer failure & TCP relay lag: (1) Added `portmap.verify_tcp_reachable()` (IPv4 `ifconfig.co` + `portchecker.io`), rejected private router WAN IPs (Double NAT/CGNAT) and externally blocked UPnP ports in `_begin_forwarding()`, added anonymous Pinggy SSH/443 signaling fallback (`bore -> pinggy -> ngrok`) in `tcp_tunnel.py`, fixed `StunPuncher.refresh()` clearing `_replies`/`_txids` + wider symmetric-NAT stride prediction + pre-warmed STUN DNS, raised `ADDR_MAX_CHARS = 128`, and scaled long lobby/pause invite codes; (2) Built `src/net/rudp.py` (`ReliableUdpChannel`: immediate ACK, 22 ms adaptive fast-retransmit, MTU-safe fragmentation, zero HoL blocking, match_state coalescing) + `UDP.tune_udp_socket()` (256 KB buffers + DSCP EF QoS) and routed 100% of active match traffic (`T_EVENTS` hitmarkers/kills/wounds/3D shots, `T_ACTION`, `T_MATCH_STATE`, `T_BUY`, `T_TEAM_PICK`, `T_MATCH_CHAT`, `T_KICK`, `T_HOST_LEFT`, `T_MATCH_LEAVE`, plus 60 Hz `T_SNAPSHOT`/`T_INPUT`/`T_PING`/`T_PONG`) directly over P2P UDP with zero TCP bytes in gameplay; (3) Added pure-UDP direct join (`T_UDP_JOIN`/`T_UDP_WELCOME`), bootstrap-TCP drop survival while UDP is live (with `resume_token` ghost-peer eviction for instant rejoin), `17 ms` clean UDP interpolation floor (`slew 0.35/s`), and honest `P2P UDP DIRECT` / `PUNCHING UDP...` / `UDP BLOCKED (TCP)` / `LAN ONLY (NO WAN)` HUD telemetry. Verified: `compileall`, `ae_normalize --changed`, `check_boundaries` (0 E / W1=106), `test_tcp_tunnel.py` (7/7 OK), RUDP 2.5 KB frag + drop recovery (31.9 ms), pure-UDP join (0 TCP sockets, 0.21 ms RTT, 17.0 ms interp), TCP-drop survival, live E2E host -> Pinggy -> client join + direct UDP punch, and targeted MP `smoke_test.py` checks. Clean Windows EXE rebuilt (`tools/build_windows.py --clean`, verified `PYZ-00.toc`, Launcher `--check-only` exit 0, Game EXE graceful boot/close exit 0, zero crash reports/personal files), zipped (`dist/Call_of_Acaristan_Windows.zip`, 570.2 MB, MD5 `c4220dd5eb7b17ed87b5c6ed1fff46f6`), and uploaded to Gofile: https://gofile.io/d/zjok3I7M

**PREVIOUS (2026-12-11): Universal 2019+ Budget Android Performance & Diagnostics Stack** - files: `src/mobile/{platform,diagnostics,__init__,touch_overlay}.py`, `src/engine3d/{gles,gl,gl_post}.py`, `src/core/{settings_store,user_settings,frame_pacer}.py`, `src/game/{perf_governor,topdown3d}.py`, `src/ui/system.py`, `src/app.py`, `tests/unit/{test_mobile_port,test_perf_governor}.py`, `docs/ARCHITECTURE_MAP.md`. Calibrated for 2019+ budget ARM64 phones (e.g. Oukitel WP50: Dimensity 6100+ / Mali-G57 MC2 / 4 GB RAM): (1) boot-time hardware profiling (`ram_bucket` 4-tier classifier, `classify_gpu`, `cpu_cores`, `device_model`, `recommended_mobile_tier`, `mobile_cap_width`) so budget phones start at Tier 2 / 416 px instead of janking down from Tier 0; (2) widened `MOBILE_TIERS` to 7 tiers (`0.45` scale / `224 px` floor), 60 s post-downgrade thermal hold-down (`MOBILE_THERMAL_HOLDDOWN_S`) stopping thermal flapping, and resolved the 2.5D -> 2D contradiction with opt-in `Performance Mode` (`mobile_perf_mode`, default OFF); (3) hardened GLES 3.0 path with `_DRIVER_QUIRKS` table keyed on `GL_RENDERER` + independent probes/off-switches (`ACA_GLES_R16F_MRT`, `ACA_GLES_MEDIUMP`, `ACA_MOBILE_PBO`) + `compile_program` `mediump` -> `highp` auto-fallback + software renderer floor test; (4) `Pacer.set_target_fps(60|30)` for clean 60 Hz cap and 30 FPS battery mode (2 fixed 60 Hz sim steps/frame, governor budget scaled to 30/35 ms); (5) on-device `mobile.diagnostics` JSON exporter (`perf_report_*.json` with hardware, GLES caps/quirks, per-scene median/p95 ms, tier timeline); (6) unified mobile `SETTINGS -> VIDEO` knobs (`Screen Fill`, `Graphics Quality`, `3D Resolution`, `Frame Rate`, `Performance Mode`, `Perf HUD` + `EXPORT REPORT`) and hid no-op PC shader toggles on mobile `IMAGE` tab. Zero PC regressions.

**PREVIOUS (2026-12-10): M7/M8 Real-Time Speed, 3D Perf, M7 Choice Mobile Confirm & Android OST Fix** - files: `src/app.py`, `src/ui/radio.py`, `src/missions/m7/{choice,raid3d,raid_hud}.py`, `src/missions/m8/revenge/{chase_set,set3d}.py`, `src/missions/m8/duty/flight3d.py`, `src/engine/assets/loaders.py`, `src/audio/audio.py`, `tools/mobile_perf_bench.py`, `tests/unit/test_mobile_port.py`, `docs/ARCHITECTURE_MAP.md`. Fixed four mobile issues: (1) Android OST silence — normalized relative paths with `os.path.abspath()` in `engine/assets/loaders.py::_abs_path` and `audio/audio.py::play_music()` so Android `SDL_RWFromFile` calls `fopen()` on extracted app files; (2) M7/M8 slow-motion — set Android `max_steps=3` (matching `MAX_DT=0.05`) and removed the adaptive `max_steps=1` clamp in `app.py` so gameplay stays 100% real-time down to 20 FPS; (3) M7 Raid 3D & M8 3D FPS — added 32-entry `_COMMS_CACHE` in `ui/radio.py::draw_comms_card`, packed `raid3d.draw_shotgun_pump` + 8-pool cap + cached `raid_hud` veil, added bounding-sphere frustum culling + quantized `put_xf` cache in `chase_set.put()`, mobile `>42 m` wheel-LOD in `put_wheeled()`, 8-light caps in `chase_set`/`set3d`, and `-45..200 m` mobile target cull in `flight3d._draw_targets`; (4) M7 ending choice accidental taps — added 900 ms mobile entry grace window + two-step Tune -> `TRANSMIT CH 1/2` confirmation in `missions/m7/choice.py` (plot-neutral, PC hover+click untouched). Gates OK: `compileall`, `ae_normalize --changed`, `check_boundaries` (0 engine / W1=106), `ae_api_snapshot check` (+0/-0), 48/48 unit tests, `mobile_perf_bench --quick` (`m7_raid3d` 3.03 ms, `m8_chase3d` 4.32 ms, `m8_ridge3d` 4.49 ms, `m8_flight3d` 12.29 ms). APK rebuilt (`120` `.so` audited clean) and shipped to Gofile: https://gofile.io/d/fIGn8izI

**PREVIOUS (2026-12-10): Universal 45+ FPS Mobile Port Overhaul** - files: `mobile/android/recipes/glcontext/{__init__.py,src/glcontext/egl.cpp}`, `src/engine3d/{gles,gl,gl_post,gl_sprites,core}.py`, `src/game/{perf_governor,topdown3d}.py`, `src/core/{config,runtime_perf}.py`, `src/engine/lighting/lightmap.py`, `src/app.py`, `src/mobile/touch_overlay.py`, `src/missions/{m1/draw3d,m2/sniper3d,m6/perf,m6/train3d,m8/duty/ridge3d,m8/duty/flight_set,m8/duty/mansion_set}.py`, `src/cutscenes/{m6world3d,oil_rig_3d,fire3d,m5martial3d,m5mid3d,weather3d}.py`, `src/ui/mp_arena_bg3d.py`, NEW `tools/mobile_perf_bench.py`, `tests/unit/{test_perf_governor,test_mobile_port}.py`, `docs/ARCHITECTURE_MAP.md`. Built the full universal 45+ FPS (< 22.2 ms) mobile performance stack with zero PC regressions: (1) GLES 3.0 PBO readback shim (`shim_glGetBufferSubData` via `glMapBufferRange`) + `shim_glUseProgram` cache in `egl.cpp` (`glcontext` 3.1.1) and lazy EGL context switching (`gles.ensure_acquired`/`yield_to_display`) eliminating 120/s `eglMakeCurrent` stalls on 2D frames; (2) lean `mediump` mobile GLES shaders (`VERT_WORLD_MOBILE`/`FRAG_MOBILE`/`_SKY_FRAG_MOBILE`/`_FINAL_MOBILE_FRAG`), 2-attachment `RGBA8 + R16F` FBO (dropping `_aux` and packing `char_lift` into `f_color.a`), small-buffer `(r.w, r.h)` async double-PBO readback (`ACA_MOBILE_PBO=1`, 4.3x-9.8x smaller readback + auto-fallback to sync) + NEON scale, and `_mobile_cap_size` (`480`/`360` px); (3) mobile `MOBILE_TIERS` DRS (`16.5/19.5 ms`, 5-frame react, `320x224` floor) + automatic 2.5D->Native 2D safety valve (`topdown3d.fallback_to_2d_for_perf()` after 45 frames >21.5 ms at max tier), fixed `_dev_sim_ms` sleep pollution in `app.py`, adaptive Android `max_steps`, tighter mobile GC headroom; (4) pure-engine half-res single-pass `LightMap.apply()` (`ACA_FAST_LIGHT=1`) and halved mobile rain draw (`core/config.py`); (5) scene outlier fixes: `ridge3d` throttled 240x168 peripheral + fast scale blur + cached packed GLB rifle & 8 Hz IK (`25.49 -> 8.75 ms`), `sniper3d` GPU `u_desat` (`5.58 -> 3.48 ms`), `oil_rig_3d` upgraded to `Renderer` + `n=8` precomputed ocean (`8.60 -> 4.95 ms`), `m6/perf` mobile `0.48` scale + DRS, `flight_set`/`mansion_set` 8-light/pool caps & tightened corridor cull, `mp_arena_bg3d` fast scale (`3.46 -> 1.56 ms`), `fire3d`/`weather3d`/`m5*` mobile caps; (6) `TouchOverlay` rolling 2 s `MIN` FPS + tier/mode Perf HUD, `tools/mobile_perf_bench.py`, and 8 new unit tests. Gates OK: `compileall`, `ae_normalize --changed`, `check_boundaries` (0 engine / W1=106), `ae_api_snapshot check` (+0/-0, 0 errors), 45/45 unit tests, `mobile_perf_bench.py` (all OK, 0 CPU sprites). Note: pre-existing `tools/engine3d_check.py` compares `c.r.surface` which GL `sniper3d.flush_to(screen)` no longer populates (screen pixels match software). Added automatic `.acaristan_egl_v2` glcontext cache invalidation in `tools/build_mobile.py`; fixed silent Android OST by normalizing relative paths via `os.path.abspath()` in `engine/assets/loaders.py` and `audio/audio.py::play_music()` (Android `SDL_RWFromFile` only calls `fopen()` when `*file == '/'`); APK rebuilt (`acaristan-0.1.0-arm64-v8a-debug.apk`, 139.6 MB, 120 bundled `.so` audited clean, verified `glcontext/egl.so` contains `glMapBufferRange`/`glUnmapBuffer`/`glGetBufferSubData`/`glUseProgram`) and shipped to Gofile: https://gofile.io/d/91FCcOLc

**PREVIOUS (2026-12-10): Full Mobile Port Contract Lock (all 4 audit tiers)** - 19 source/test files + map: `src/mobile/{platform,aim_assist,touch_overlay}.py`, `src/ui/{widgets,upload_os,hud,match_screen}.py`, `src/app.py`, `src/missions/{m0/__init__,m1/hotwire,m2/sniper3d,m3/flow,m3/systems,m6/yard_hud,m7/farmyard,m7/goat_rescue,m7/systems,m8/revenge/beats}.py`, `tests/unit/test_mobile_port.py`, `tests/unit/test_m5_ending.py` (harness `MOUSEBUTTONDOWN`), `docs/ARCHITECTURE_MAP.md` section 7.0. Exit/pause lockouts: Upload OS ESC -> pause at top level, crafting, cutscene II pause/skip/quit unified in `_PausedState`, DEATH ESC, mobile double-back MENU exit, SETTINGS save-failure exit, SLOT_SELECT clickable BACK, M1 safe-keypad cancel. All mission beats advance via K_e/touch; M2/M3 Upload OS clickable in WIDE/FULL via `window_to_canvas`, touch ARM, Android soft keyboard; context-aware per-scene touch layouts + MP defusal BUY/DROP/TAB; `_is_game_shoot_locked()` guards 2D auto-fire. Gates OK: compileall, ae_normalize, check_boundaries (0 engine / W1=106), ae_text_check, ae_api_snapshot (0 errors), 37 unit tests, m5_finale_cut_check, m5_shadow_check, targeted smoke, `smoke_test.py --fast` (first run transient m8 trap probe flake, clean on rerun). Supplied full-flow probe needed picker x=360 (x=300 misses rows at 1516px); corrected probe OK. APK rebuilt via `python tools/build_mobile.py --debug` (native audit 120 .so clean) and uploaded: https://gofile.io/d/5Wqy6nPc

**PREVIOUS (2026-12-09): Mobile Port 7-Issue Fix Pass (Aim Assist, Molotovs, +75% HP, Voice Audio, Mobile UI, App Icon, 2D Menu Phone Silence)** - files: NEW `src/game/content/strings/mobile_en.json`, NEW `mobile/android/{icon,icon_fg,icon_bg,presplash}.png`, `src/mobile/{__init__,platform,aim_assist,touch_overlay}.py`, `src/entities/{player,weapons}.py`, `src/audio/{audio,voice}.py`, `src/core/config.py`, `src/ui/{main,menu_egg,system,kit,arena_view}.py`, `src/app.py`, `src/missions/{walking_sim,m1/draw,m1/update,m2/update,m3/world,m3/systems,m4/systems,m5/systems,m6/train3d,m6/yard3d,m7/raid3d,m8/revenge/trap3d,m8/revenge/chase3d,m8/duty/mansion3d,m8/duty/flight3d}.py`, `mobile/android/buildozer.spec`, `tools/build_mobile.py`, `tests/unit/test_mobile_port.py`, `docs/ARCHITECTURE_MAP.md`. Fixed all 7 mobile issues: (1) Aim assist now anchors the 2D `FIRE` stick dynamically to thumb-down with a `0.28` drag deadzone + sticky hysteresis (eliminating off-center tap crosshair flings), projects through `topdown3d.View.screen_sim(..., h=1.2)` in 2.5D, aligns `weapons.py` shots with `locked_enemy_2d()`, and uses live camera-space `atan2` deltas across M6 `train3d`/`yard3d`, M7 `raid3d`, and M8 `trap3d`/`mansion3d`; (2) Molotovs restored (`STATE.player_bottles`, `MOL` emits `K_g`, independent M1 `BRK` slot); (3) Mobile-exclusive `+75%` single-player campaign HP (`scale_campaign_hp`, proportional bandage heals, M8 hull damage scaling, safe M3 wing handoffs, PC & MP PvP untouched); (4) Voice audio restored by incrementally transcoding all 446 matched lines via `ffmpeg` to 44.1 kHz stereo OGG + deterministic `mobile_voice_map.json`, locking Android mixer to `buffer=2048, allowedchanges=0`, and adding NumPy-accelerated `_radio_samples_fast_np` + writable Android radio cache; (5) Mobile-native UI & Controls (`mobile_en.json` string overlay, PC Key Bindings & Windowed/Fullscreen hidden in Settings on mobile, Touch Control Layout card, `TAP TO SWITCH`, suppressed `kit.key_hints`, M1 `[BRK]`); (6) Android 512px icon, adaptive foreground/background, and presplash generated from `assets/art/trailer_icon.png` and wired into `buildozer.spec` (+ `glb` ext); (7) `ui/menu_egg.py` & `ui/main.py` silence rotary phone ringing & overlays whenever `menu3d` is disabled (`ACA_MENU_2D=1`). Verified: `compileall`, `test_mobile_port.py` (22/22 OK), `check_boundaries` (0 E, W1 106), `ae_normalize --changed`, and Android debug APK rebuild.

**PREVIOUS (2026-12-09): Rig Bombing Cutscene Zero-Lag + Twin-Stick Mobile Controls & Aim Assist Overhaul** - files: NEW `src/mobile/aim_assist.py`, `src/mobile/{__init__,touch_overlay}.py`, `src/missions/{walking_attack3d,walking_sim,m6/train3d,m6/yard3d,m7/raid3d}.py`, `src/entities/weapons.py`, `src/ui/system.py`, `src/app.py`, `tests/unit/test_mobile_port.py`, `docs/ARCHITECTURE_MAP.md`. Fixed Rig Bombing cutscene lag (`walking_attack3d.py` capped to `360x252` on mobile, pre-baked sky/moon/clouds, cached packed GL collapsed wrecks + quantized `fire3d` smoke/flame surfaces, reused buffers -> 8.09 ms/frame with 3 burning wrecks; `walking_sim.py` cached observation panel); overhauled mobile controls & aiming: 2D top-down 360° twin-stick `FIRE` stick (drag to aim+shoot continuously incl. semi-auto, quick-tap for 360° auto-lock, 28° mobile magnetism cone + 26°/0.88 shot assist in `weapons.py`, amber ZARYA-86 target-lock diamond), decluttered mode-aware HUD (no misleading `ADS` in 2D — context `MOL`/`BRK`/`WEP`, pulsing `USE`, minimal `WALK` HUD), and COD-Mobile 3D controls (acceleration curve + `Touch Sensitivity` slider in Settings -> Controls, tap-to-toggle `ADS` with `0.52x` precision damping & auto-untoggle on reload/pause, `0.62x` target slowdown, and 3D screen-space aim assist across M6 `train3d`/`yard3d` and M7 `raid3d`). Verified: `compileall`, `test_mobile_port.py` (14/14 OK), `check_boundaries` (0 E, W1 106), LF check, and Android debug APK rebuild.

**PREVIOUS (2026-12-09): Zero-Lag Mobile Main Menu / 3D Cutscenes & Universal Touch Dismissal** - files: `mobile/android/main.py`, `src/core/save_system.py`, `src/ui/{main,menu3d}.py`, `src/engine3d/{core,gl,gl_post}.py`, `src/game/perf_governor.py`, `src/cutscenes/{intro3d,van3d,m6world3d,m6fx3d,post3d}.py`, `src/app.py`, `src/missions/{m3/systems,m3/draw,m4/flow,m4/draw,m5/flow}.py`, `tests/unit/test_mobile_port.py`, `docs/ARCHITECTURE_MAP.md`. Eliminated Android Main Menu lag (`ACA_MENU_2D=1` default on Android, `menu3d` `_glow_sprite` GPU `_gl_spec` + zero CPU motes -> `cpu_sprites=0` + `480x336` on GLES, 0.5 s `save_system` stat TTL, cached footer/slot-card text + leaner 2D rain under `ACA_FAST_2D=1` -> 0.46 ms desktop 2D menu); eliminated `D:158` 3D cutscene lag on both GLES and SoftwareRenderer (`ACA_MOBILE_3D_FAST=1` skips GLES depth/pdepth readbacks via painter-order sprite composite and disables SSAO/SSR/volumetric/bloom/AA/shadows in `gl.py`/`gl_post.py`/`perf_governor.py`, caps cutscene FBO/software width to `448`/`360`, skips CPU Bayer `grade_cine`/2-pass `present_crisp`/`post3d.apply_post`/full-screen `_advance_grain`, vectorizes `SoftwareRenderer._emit_np()` + cached face packs + sub-pixel cull + compact near-straddle vertices, memoizes `intro3d._towers`, and vectorizes `intro3d._sea` + `van3d` software path); fixed all keyboard-only / `[E]` touch soft-locks (`active_read_note`, `mission2_card`, `_NotebookInspectState`, `_BriefingState`, `_WalkState` dialogue, `_CutsceneState`, M3 interrogation, M4/M5 dialogues now accept tap/click + `ESC`, with `_is_game_modal_ui_active` updated). Verified: `compileall`, `test_mobile_port.py`, `ae_normalize --changed`, `check_boundaries`, and headless benchmarks. Live APK rebuild & phone check left to owner (`python tools/build_mobile.py --debug`).

**PREVIOUS (2026-12-09): Android Mobile Port FPS, Touch Reliability & Resolution/Fill Overhaul** - files: `mobile/android/{main.py,recipes/pygame/__init__.py}`, `src/mobile/{__init__,platform,touch_overlay}.py`, `src/core/{config,settings_store,user_settings,frame_pacer,save_system}.py`, `src/game/{input_adapter,topdown3d}.py`, `src/engine/lighting/lightmap.py`, `src/engine3d/core.py`, `src/ui/{main,system,match_screen}.py`, `src/app.py`, `src/missions/{m2/update,m3/systems,m4/systems,m5/systems,m6/systems,m6/train3d,m6/yard3d,m7/choice,m7/raid3d}.py`, NEW `tests/unit/test_mobile_port.py`, `docs/ARCHITECTURE_MAP.md`. Fixed `< 1 FPS` bottlenecks (Android `700p` aspect-matched `FULLSCREEN|SCALED` GPU bilinear presentation, pre-rendered `.convert_alpha()` `TouchOverlay` sprites removing full-screen `SRCALPHA` blit, cached menu rain/ember sprites, `save_system.load_data()` stat-keyed cache cutting 2D menu frame time 11.19 -> 3.14 ms, format-converted `LightMap`/vignette/scanlines, Android busy-spin off + `max_steps=2`, ARM64 `-O3 -ftree-vectorize` pygame recipe, fast flat-shaded Android `SoftwareRenderer` + optional `Perf HUD`); fixed unreliable touch (`SDL_TOUCH_MOUSE_EVENTS=0` + `touch=True` suppression, same-frame `TouchOverlay.process_event()` updating `pointer_canvas()` for `get_scaled_mouse()` in all modes, `get_mouse_pressed()` for held `FIRE`/`ADS`, modal UI passthrough inside `GAME`, floating left thumbstick, drag-to-aim on `FIRE`, Android Back -> `ESC`, focus-loss release, Android accelerometer joystick filter, and Android `set_grab` guards); improved resolution & trimmed black sidebars (`WIDE` 16:9 default / `FULL` / `FIT` in Settings -> Display with cached ZARYA-86 dark rails, mobile `quality_3d=1` with M1–M6 staying fast 2D without GL, bundled mono font in `TouchOverlay`, `PREVIEW_MIN_H=700`). Verified: `compileall`, `test_mobile_port.py` (7/7 OK), `ae_normalize --changed`, `check_boundaries` (0 E, W1 106), headless perf probe (`present+overlay` 0.32–0.57 ms, 2D menu 3.14 ms). Live APK rebuild & phone check left to owner (`python tools/build_mobile.py --debug`).

**PREVIOUS (2026-12-06): Unified 2.5D/3D HUD + Option C upper-left comms + UI polish fixes** - files: `ui/{tactical_hud,radio,hud,system,main,mp}.py`, `engine/ui/std/{objective_banner,hostiles,health_bar,weapon_panel}.py`, `missions/{m1/draw,m2/draw,m3/systems,m4/draw,m5/draw,m6/draw,m6/yard_hud,m6/train3d,m7/raid_hud,m8/duty/mansion_hud,m8/revenge/trap_hud}.py`, `docs/ARCHITECTURE_MAP.md`, this status. Unified 2.5D (M1-M6) HUD to the warm charcoal/amber ZARYA-86 palette with bottom-left HP and bottom-right Weapon+Molotovs matching 3D; added dark translucent scrims + amber/green accent bars to 3D HUD (`minimal_hud=True`); unified all in-game character speech/radio to Option C upper-left tactical comms cards (`anchor="upper_left"` + `ui.radio.draw_comms_card` with 2x pixel portraits including `ALEX`/`BODI`/`UCILEV`); fixed Pause modal live 3D weapon ammo (`STATE._hud3d_weapon`), hid empty Main Menu slot card on fresh install, and clipped Multiplayer empty-state sweep bar around text. Verified: `compileall`, `ae_normalize --changed`, `check_boundaries` (0 E, W1 106), `ae_api_snapshot check` (+0/-0), `smoke_test --fast` (`SMOKE TEST: OK`), live GL screenshots visually checked, and clean Windows EXE rebuild (`tools/build_windows.py --clean`).

**PREVIOUS (2026-12-06): Full campaign/UI/MP crash & soft-lock sweep + M7 farmyard footstep crash fix** - files: `src/missions/m7/farmyard.py`, `src/app.py`, this status (no `ARCHITECTURE_MAP.md` structural changes). Played all 79 dev-jump stages (M0-M8 Revenge+Duty, Walking Sim, cutscenes) in real GPU GL loop + 41 checkpoint restarts + 10 SoftwareRenderer fallback scenes + UI/minigame flows + static AST `self.<method>()` & `module.ATTR` audits across all 532 files. Fixed: (1) P0 crash in `src/missions/m7/farmyard.py:1371` (`M.YARD` -> `M.FARM_GRID`) where the first footstep in M7 chores/prep raised `AttributeError`; (2) P2 dev-only `--dev-safe` callback in `src/app.py:1420` (`_m1._on_safe_opened` -> `interactions._on_safe_opened`). Verified: 0 missing `module.ATTR` across `src/`, `m1-safe`/`m7-chores`/`m7-prep` live loop OK, `compileall`, `ae_normalize --changed`, `smoke_test --fast` (`SMOKE TEST: OK`), clean Windows EXE rebuild (`tools/build_windows.py --clean`), Launcher `--check-only` + Game EXE boot check OK.

**PREVIOUS (2026-12-02): Textured pixel-art character materials + bind-pose AO** - files: NEW `tools/tex3d_draw_chars.py`, NEW `assets/tex3d/char_{cloth,gear,metal,hair,skin}{,_m}.png`, `tools/tex3d_materials.py`, `src/engine3d/{textures,gl}.py`, `docs/ARCHITECTURE_MAP.md` §2/§3/§11 + this status. Authored 5 neutral-mean 64x64 pixel-art character textures (`char_cloth` 36 texels/m, `char_gear` 42, `char_metal`/`char_hair` 52, `char_skin` 44) + paired Height/Roughness/AO `*_m.png` maps (38/64 total `tex3d` layers) and upgraded `gl.py` rig VBO (`_RIG_FLOATS=19`: `in_uv`, `in_tex`, `in_ao`) with bind-pose box-mapped UVs, per-face material classification (keeping `face`/`face2` decals crisp untextured), and baked bind-pose part cavity/hem AO; escape hatch `ACA_CHAR_TEX=0`. (Note: experimental live `PlantedFootIK` was removed per owner feedback; locomotion stays on the original `locomotion_pose`/`pose_run` gait.) Verified: `compileall`, `ae_normalize --changed`, `check_boundaries` (0 E, W1 106), `engine3d_check.py` (GL 5.3 ms, worst diff 5.71% OK).

**PREVIOUS (2026-12-01): RPE6 Exporter EXE tkinter fix + M6 train3d `_reduced_motion` crash fix** - files: `rpe6_exporter.py`, `tools/rpe6_export_core.py`, `tools/build_rpe6_exporter_exe.py`, `src/missions/m6/train3d.py`, `docs/ARCHITECTURE_MAP.md` §12 + this status. Root causes: (1) `dist/RPE6 Exporter.exe` crashed on launch with `ModuleNotFoundError: No module named 'tkinter'` (`dist/crash_rpe6_exporter.txt`) because PyInstaller reused a stale `build/_rpe6_exporter_work/` TOC cache where `tkinter` had been marked `MissingModule` and `tcl_tk` data files were omitted, while `--windowed` re-raising hung headless `--check-gui`/`--cli` calls; fixed by preflighting `tcltk_info`, wiping `work_dir` and passing `--clean`, asserting `tkinter` in `PYZ-00.toc`, handling frozen errors without blocking dialogs on CLI/`--check-gui`, skipping `WindowsApps` Python stubs in `find_python_exe`, and rebuilding `apps/RPE6 Exporter.exe`; (2) `TrainScene.draw()` in `src/missions/m6/train3d.py:4020` called nonexistent `self._reduced_motion()` (hard `AttributeError` crash on frame 1 of M6 Train) — added `TrainScene._reduced_motion()` delegating to `STATE.reduced_motion`. Verified: rebuilt `apps/RPE6 Exporter.exe` passes `--check-gui` and `--cli` (`3d_fps`/`3d_tps`/`2d_topdown` + `verify.py` OK), M6 `train3d` begin/update/draw OK, `compileall`, `ae_normalize --changed` OK.

**PREVIOUS (2026-12-01): 2.5D top-down visual parity fix (M1-M5 + Walk -> M6 standard)** - files: `game/topdown3d.py`, `missions/{walk3d,m1/draw3d,m2/draw3d,m3/draw3d,m3/wings3d,m4/draw3d,m5/draw3d}.py`, `docs/ARCHITECTURE_MAP.md` §3 + this status. Root causes why M2 (and M1/M3/M4/M5/Walk) looked dark, blurry and zebra-striped compared to M6: (1) `topdown3d.TEX_SCALE = 1/3.0` stretched procedural `tex3d` 3x larger while M6 bypassed `u_uvs` (`in_tex < -1.5`), now `TEX_SCALE = 0.62`; (2) M1-M5/Walk stacked low `NIGHT` ambient (`0.28..0.36`), crushed `AMBIENT` (`78..122`), dark-crush `lut3d` (`winter_noir`/`moon_estate`), short fog (`32..64`), and lacked `light_albedo=True`/`light_gain=1.1`/`char_lift=0.85` (saved/restored in `finally:`); (3) M1/M2/M4/M5/Walk emitted screen-space `"reflect"` sinusoid zebra-stripe ladders under lamps; (4) M2 (`m2/draw3d.py`) had `rain_ripples=0.45` on a dry highway, misaligned `st_*` `_lamp_head` offset (`col 17/53`), dark `ASPHALT=(34,36,37)` and bare road/barriers — tuned to `AMBIENT=(74,86,114)` / `AMBIENT_CONTROL=(118,130,114)` / `NIGHT ambient=0.42`, `light_gain=1.05`, `rain_ripples=0.0`, `wetness=0.14`, `ASPHALT=(42,46,50)`, asphalt joints, concrete shoulders/curbs, lane arrows, grates/manholes, and hazard-striped jersey barriers so Route 12 keeps M6's dark night contrast without looking washed out. Verified: `compileall -q src/game src/missions`, `ae_normalize --changed` (`AE NORMALIZE: OK`), and rendered GL screenshots across M1-M6 + Walk visually checked (fast-mode per cerebrum).

**PREVIOUS (2026-12-01): Shared procedural 3D tanker kit (M2/M8/cutscene)** One procedural kit now owns the intact IPA tanker (inspected LED + headlights), growing south-side fuel slick, blast-ruptured wreck (peeled petals, sheared baffles, gutted cab, recessed embers), and the Guard bed-mounted tank; four hosts wire to it instead of maintaining separate box stacks. M2 2.5D adds the blinking red detonator glow and warm headlight glows; M8 Revenge drops the flat emissive ember slab from `_fortifications`; the Route 12 cutscene caches a base mesh and `rot_y(yaw+90)` maps the -X nose into its +Z frame; Duty keeps `CS.put_wheeled` and the exact beacon/headlight anchors. Contract deviation: supplied wreck bumper/ladder literals overran the probe's ±4.05 m X bound (rotated extent ~±4.16), so those two placements were pulled in to ±3.92 m; geometry is otherwise verbatim. Gates: `compileall -q src tools`, `ae_normalize --changed` (OK, 1 pre-existing kept CRLF), `check_boundaries` (0 E, W1 106), `smoke --only m2,m8` OK, geometry probe OK (M8 wreck x -3.91..3.92, z -1.48..1.44, min_y 0; `cpu_sprites=0`), `_shots/tanker_after.png` rendered and visually checked (all six panels clean).

**PREVIOUS (2026-12-01): KRAPNET // MULTIPLAYER v2 1080p60 Trailer Overhaul** - files: `tools/trailer_mp/{__init__,score,stage,scenes,render,vertical}.py`, `docs/ARCHITECTURE_MAP.md` §12 + this status (zero `src/` edits). Rebuilt the trailer into a tight 50.53 s (24-bar @ 114 BPM) 1080p60 master + 33.68 s 9:16 60 fps vertical Short + thumbnails in `outputs/trailer_mp/` addressing every forensic review item: native 1080p-centered crosshair (fixed top-left `hud3d` ghost), instant rain-drenched Print Works TPS->FPS hook at `0.00 s`, active strafing/peeking/ducking/return-fire enemies & squadmates, realistic Romanian player handles (zero bot IDs), live 3D SZ-84 LCD (`4471` + `00:03..00:00`), 0.58 s dead musical silence + tension riser into violent SZ-84 detonation, visible Bolt Sniper bolt-cycle after unscoping, studio-pedestal Outfitter, golden-sunset Fallow Yard & crisp winter Border Rail lighting variety, pure gamer-speak copy (`7 MAPS · 3 MODES`), rain/wind ambience, and 2 real radio VO callouts (`VO_058`/`VO_178`). Verified: `compileall`, `ae_normalize --changed`, v2 contact sheet + 5 forensic stills, `ffprobe` (`1920x1080` 60 fps 50.53 s / `1080x1920` 60 fps 33.68 s) + both thumbnails OK. Live playback review left to the owner.

**PREVIOUS (2026-12-01): 4-Pillar 3D/2.5D Graphics Overhaul (Shadows, Materials, Atmosphere, Post-FX)** - files: `engine3d/{core,gl,gl_post,gl_sprites,textures}.py`, NEW `tools/tex3d_materials.py` + 32 paired `assets/tex3d/*_m.png` (Height/Roughness/AO), NEW `game/grade3d_luts.py` (16^3 3D LUTs), `game/{perf_governor,fpv3d,fpv_meshes}.py`, `cutscenes/{m5fx3d,m6fx3d,m7world3d}.py`, `engine/render3d/blast_sprites.py`, `missions/m6/{train3d,train_combat,yard3d}.py`, `missions/m7/raid3d.py`, `missions/m8/duty/{mansion_set,mansion3d,flight_set,flight3d,flight_fx,ridge3d}.py`, `missions/m8/revenge/{set3d,chase_set}.py`, `ui/arena_view3d.py`, `docs/ARCHITECTURE_MAP.md` §3 + this status. Upgraded `gl.py` to 64-layer `(64,2)` RGBA32F `u_mat_lut` + `u_mat_tex` array, rotated Vogel-disk Poisson PCF (4/8 taps) + slope-scaled bias on sun/spot shadows (`SPOT_MAP_HI=768`), crease-angle smooth normals on rigs/FP viewmodels/vehicles, world-space macro-weathering/dampness/snow dusting, per-slot rig cloth/skin/gear/gunmetal shading + hemisphere ground-bounce, FP gunmetal env-reflection + GPU barrel smoke wisps, exponential in-scattered fog, and vertex foliage wind sway. `gl_sprites.SkyPass` upgraded to perspective-projected fBM storm clouds with moon rim-scattering and sodium under-glow. `gl_post.py` adds half-res raymarched volumetric spot/sun beams + bilateral blur, IGN + 2-pass separable cross-bilateral SSAO, organic noise puddles + rain ripples + 3-step binary-refined SSR, depth/normal-gated edge-aware silhouette FXAA, identity-preserving AgX tonemapping, and `16^3` 3D LUT support; `PerfGovernor` sheds `vol`/`aa` before resolution. Rolled out `set_sun_shadow()` across M7/M8/cutscenes + shadow-casting spotlights + GPU sprite tags (`cpu_sprites=0`). All upgrades gate behind `ACA_SHADER_UPGRADE` (default `1`) and `quality_3d`. Gates: `compileall`, `ae_normalize --changed`, `check_boundaries` (0 E, W1 106), `engine3d_check` (10.6 ms, OK), live GPU `scale=1.0/0.75` probe, and 4-scene A/B contact sheet (3.7-7.7 ms steady-state, 0 CPU sprites) all OK. Live interactive spot-check left to the owner.

**PREVIOUS (2026-12-01): M8 assassination pacing / camera-continuity / audio-sync pass** - files: `m8_audio.py`, `m8/revenge/{kill_cine,kill3d,kill_gore}.py`, map §17 + FILE_INDEX + this status. Continuous sideways standoff (`CINE.standoff_camera` + `STANDOFF_ENTRY/AIM0/AIM1`) carries the live frame into `impact` via `kill3d._impact_cam0` with no cut; play opens already raised (`lb=1.0`, `RAISE_S=0`), tighter aim limits/sens and projected zone reticle. Pre-shot line retimed (`LINE_AT=0.20`, CPS 19.5, `BODI_S=3.2`); branch cuts/quiet/fade tails tightened and micro-slowmo confined to impact shock; `m8_bodi_shot` replaces the pre-baked burst blob with 3 1:1 synced reports at 0/0.14/0.29 s (hitstop only on shot 3); `m8_kill_blast` shortened to 1.95 s with a 0.68 s tinnitus tail; grate-drip onset moved to age 0.55 s. Contracts unchanged (`shots==1`, last cut `"witness"`, `on_kill_done("shot")` once). Fixed a pre-existing corrupted duplicate `force_finish` block at `kill3d.py` tail that broke `compileall` (`return Falsece_finish(...)`). Gates: `compileall`, `ae_normalize`, `check_boundaries`, `ae_api_snapshot`, `smoke --only m8` all OK; timed `--dev-mission8-kill` boot 12 s, clean close, no crash reports. Visual feel is the owner's call.

**PREVIOUS (2026-12-01): M8 kill-camera sideways-framing restoration** - files: `m8/revenge/kill3d.py`, `m8/revenge/kill_cine.py`, map §17 + this status. Removed the `if shot is None:` OTS aiming branch and restored the intro target to `VY + 1.0`; `impact` now opens on the same sideways catwalk two-shot as aiming (non-headshot holds it, headshot pushes in toward the skull) so the trigger pull has zero camera jump. All gore/audio/continuity from the previous pass untouched. Gates: `compileall`, `ae_normalize`, `smoke --only m8` all OK; timed `python acaristan.py --dev-mission8-kill` boot stayed alive 12 s and closed cleanly with no crash report (an empty `hang-*.txt` marker was transient/removed). Visual feel of the restored cut is the owner's call.

**PREVIOUS (2026-11-30): M8 Vasile assassination gore overhaul** - files: NEW `src/missions/m8/revenge/kill_gore.py` + `kill_cine.py`, `kill3d.py`, `m8_audio.py`, `cutscenes/m8films.py`, map §10/§17 + FILE_INDEX + this status. `kill_gore` owns GPU-native `ParticlePool`/`DecalPool` gore, bone-locked entry/exit craters, sculpted shattered craniums for head-blown poses, grounded rail/sign smears, through-grate drips onto the asphalt, bouncing red Fallow 12 hulls, bootprints, drag trail and resting tissue/bone; `draw_aftermath()` is shared by `m8films._body` for descent continuity. `kill_cine` retimes all four branches (Bodi 3-round upward burst, cough convulsion, `shake_offset`/`vasile_dx`), `kill3d` routes wounds/FX through `GORE`, `m8_audio` adds seven new cues (`shot_pcm` cache 128). Contracts preserved: `shots == 1`, last cut `"witness"`, `on_kill_done("shot")` unchanged, no `ui/`/`src/engine/` imports. Gates: compileall, `ae_normalize`, `check_boundaries` (0 E, W1 106), `ae_api_snapshot` (+0/-0), `smoke --only m8` all OK; headless four-branch + descent contact sheet `_shots/kill3d_gore_check.png` (14 frames) rendered. Probe adaptation: supplied script called nonexistent `sc.abort()` -> `sc.set_paused(True)`, plus `SDL_VIDEODRIVER=dummy`. Live `--dev-mission8-kill` play check left to the owner.

**PREVIOUS (2026-11-30): Final CI red cleanup (D5 wallpaper, M6 routing, build hidden imports, asset bakes)** - files: `ui/menu3d.py`, `m6/train3d.py`, `tools/build_windows.py`, rebaked `assets/baked/m1/*` + `m3/*`, map §3/§17 + FILE_INDEX + this status. Wallpaper now loads via `engine.assets.load_image` (E4-clean). Officer slot 3 walks `z=7.95` past `(10.0, 0.58, 7.95)` clearing streetlamp/ticket machine/bin; reserve rifle slot 11 spawns 17.6 s so the truck walk-on reaches cover at 17.60 s, before its 18.0 s first burst. `launcher`/`launcher.*` hidden imports scoped to `launcher_hidden` only - the game analysis resolves root `launcher.py` ahead of `src/` and logged `Hidden import ... not found`; the rebuild confirms zero such warnings. Rebaked m1/m3: 0 stale, 0 mismatched (7 non-failing alpha-fringe lint warnings remain). Gates: `ae_bake --check --lint`, normalize, compileall, 80 targeted unittests OK, `check_boundaries`, `ae_ci.py --quick` (**AE CI: OK**), `sync_arch_map --check`, `build.bat --clean` + launcher `--check-only`, graceful clean-launch probes of the game EXE and all three dev scenes (no crash/hang reports). Clicking through menu -> fresh slot -> gameplay and visual inspection of the three scenes remain the owner's call.

**PREVIOUS (2026-11-30): 3D cutscene visual sweep + baked-gun support grips** - files: `cutscenes/{m6world3d,m6films,m7world3d,m5ending3d,m5martial3d,m5mid3d}.py`, `m8/revenge/{chase_set,chase3d}.py`, `version.json`, `d6_baseline.json`, map §2.1/§17 + FILE_INDEX + this status. Applied the owner's six-item diff by exact context (line numbers drifted; chase3d's FX block had moved). M6 beige lamp quads -> soft `set_pools` helpers merged into m6films; M7 burning house no longer lit (`burn=True` gates WIN_LIT/trim/porch bulb); Guard jeep lenses unlit with cached `jeep_beacon`/`put_jeep_beacon` driven per-frame by `chase3d._draw_fx` for chasers and the crossing blocker. Support hands re-solved against real `hold.GRIPS` guard..fore via `m5ending3d._support_grip`; `life_pose` now runs before `_k9_stance`; M5 Ucilev re-solved against the baked `sniper_rifle` grip. **Deviation:** supplied `"ready"` mode on `m6_insert_ground` still measured 0.022 m; probe showed `"port"` gives 0.000 m with identical breathing. `ae_d6_gate.py --update` wrote the new baseline (exit criterion met; first run reports deltas vs the OLD baseline by design, plain rerun OK). Removed stray `assets/3D/*.pdf`; version.json bumped to 2026-11-30 with the 5-arena/Bomb Defusal note. Gates: normalize, compileall, `ae_hold_check` (0 shots), `ae_d6_gate`, `check_boundaries`, `ae_api_snapshot`, `ae_text_check`, `smoke --only m5,m6,m7,m8`, `sync_arch_map --check`, `build.bat --clean` + launcher `--check-only` all OK. `ae_ci --quick` still FAILs on pre-existing asset bakes (13 stale/3 mismatched) and 3 unit tests (`ui/menu3d.py:516` raw loads, 2 M6 train guard-route tests) in untouched files. Visual spot-checks of the three scenes left to the owner.

**PREVIOUS (2026-11-30): Host-side event feedback + gore realism** - files: `net/match.py`, `ui/arena_gore3d.py`, `ui/arena_view3d.py`, map §16/§17 + this status. Root cause 1: `send_events()` only fanned events out to peers, so the host's `_play_events()` drained an empty queue - no blood, killfeed, hit markers or bomb FX for the shooter; it now calls `_accept_events(pkt)` locally before `_send(pkt)`. Root cause 2: oversized concentric octagon craters with pitch-black centers and 5.6 cm wall drips; replaced with clipped blocky crimson quads + dark-clot centers + fine drips, smaller radii, exit holes only for heavy/SG weapons, all MP weapon IDs in `_WPN_KIND`, darker arterial wall lobes and slim tapered drips, and `_near_same()` dedup within 22 mm. Adaptation: the `arena_view3d` hunk drifted (`weapon=wpn` vs `weapon=weapon`) and was applied by direct edit. Gates: `ae_normalize`, `compileall`, `check_boundaries` (0 E, W1 106), `ae_api_snapshot check`, `smoke --only mp,arena,match` - all OK. Two-window visual symmetry check left to the owner.

**PREVIOUS (2026-11-30): AKS-74U (kg74u) GLB importer + MP runtime wiring** - files: NEW `tools/ae_import_kg74u.py` + `src/game/content/meshes/kg74u.mesh.json`, `engine3d/hold.py`, `ui/mp3d.py`, `game/fpv_meshes.py`, map §8/§16/§17 + this status. Reuses the k93d GLB reader, maps (z,y,x) into gun space with flipped winding, clusters at 1.2 mm: 2620 raw tris -> 2512 faces / 1385 verts, 0.730 m long. Meta muzzle/butt/guard/fore/sight/front_sight are mirrored in `GRIPS["kg74u"]`; MP rig and `_BAKED_STEM` now use the kg74u bake instead of ak74; FP fit reads baked sight/fore landmarks, adds tritium dots to the GLB's rear notch/front post and re-sizes hip/ADS/lhand. Story Mode's `ak74.mesh.json` + `GRIPS["ak74"]` untouched. Adaptation: the hold.py GRIPS hunk matched but the `_KG74U` insertion hunk missed on an indentation/line-number drift and was inserted by direct edit. Gates: import, `ae_normalize`, `compileall`, `check_boundaries` (0 E, W1 106), `ae_api_snapshot check` (+0/-0), `sync_arch_map.py --write`, `smoke --only mp,arena` - all OK.

**PREVIOUS (2026-11-30): LAN room discovery + relay responsiveness root-cause fix** - files: `net/discovery.py`, `net/client.py`, `ui/mp.py`, `ui/match_screen.py`, `app.py`, `tools/smoke_test.py`, `tools/test_multiplayer_ui.py`, map §16/§17 + this status. Fixed stale ghost rooms (unpolled UDP 27018 backlog drained 24 packets/frame on browser re-entry), missing withdrawal packets/4.5 s TTL/two competing scanner sockets/self-PC echo, and slow search (350 ms synchronous `discover_master`, 1.2 s passive beacons, 4 s TCP connect). Discovery now has active probes on 27019, bye+tombstones, TTL 1.4 s, per-process instance/room_id/machine/phase filtering, cached multi-NIC broadcast targets, idle backlog discard and one process-wide shared scanner; `MatchScreen` beacons only in the `lobby` phase and closes the scanner when hosting; `app.py` flushes + re-probes on match close; `mp.relay_stop()` clears cached rows. `MPRelayClient` gets `target()`/`set_target()`, honours `_want_connect`, short local timeouts and gentle backoff. Adaptations: smoke's `_FakeClient` needed a `target()` method; `lag_compensation_real_network_path` flaked once (passes standalone soak and on rerun). Gates: `compileall`, `ae_normalize`, `check_boundaries` (0 E, W1 106), `ae_text_check`, `test_multiplayer_ui.py` (6 tests), `smoke --only mp,arena,match,udp,client` - all OK.

**PREVIOUS (2026-11-30): Pure pixel typography (Jersey 15 + Departure Mono)** - files: rewritten `tools/download_fonts.py` + `assets/fonts/{Jersey15-Regular.ttf,DepartureMono-Regular.otf}`, `core/config.py`, `ui/kit.py`, `ui/main.py`, `ui/mission_complete.py`, `ui/mission_failed.py`, `ui/system.py`, `ui/widgets.py`, `cutscenes/engine.py`, map §8/§16/§17 + this status. Supersedes PT Sans Narrow/Courier Prime (left on disk, unused): Jersey 15 is the 15 px grid display face, Departure Mono the 11 px grid UI/dossier/terminal face. `_CrispFont` in both config and kit forces `antialias=False`; it also converts the resulting 8-bit surface to 24/32-bit because `cutscenes/m7runner._fit_text` still smoothscales text (first smoke run failed with "Only 24-bit or 32-bit surfaces can be smoothly scaled"; fixed by the conversion, and `widgets.py` uses nearest `pygame.transform.scale` instead of smoothscale). SysFont labels in widgets/pause/death/failure move to `kit.font()`; title sizes recalibrated (menu 30/90, rows 30, stamp 22, cutscene 60, death 75, server 45). `download_fonts.py --force` fetches both faces (Departure Mono from the v1.500 release zip) and `--check` passes. Gates: download + check, `compileall`, `ae_normalize`, `ae_text_check` (21/21 fit), `ae_api_snapshot check`, `check_boundaries` (0 E, W1 106), `smoke --fast`, `preview_mission_complete.py` - all OK; preview visually shows hard pixel edges. Optional cleanup of the three unused OFL TTFs left to the owner.

**PREVIOUS (2026-11-30): Noir Birocratic Est-European typography integration** - files: NEW `tools/download_fonts.py` + `assets/fonts/{PT_Sans-Narrow-Web-Bold,CourierPrime-Regular,CourierPrime-Bold}.ttf` + `TYPOGRAPHY_LICENSES.txt`, `core/config.py`, `ui/kit.py`, `ui/main.py`, `ui/mission_complete.py`, `cutscenes/engine.py`, `ui/system.py`, `tools/build_windows.py`, map §8/§16/§17 + this status. PT Sans Narrow Bold is the new display face (Oswald fallback via `_pick_font()`); Courier Prime Regular/Bold is the dossier/dialogue face (IBM Plex Mono fallback) through two new `kit.font()` weights; IBM Plex Mono stays on compact 10-14 px HUD telemetry so all 21 text fit slots pass. Removed `SysFont("Impact")`/`SysFont("Arial Black")` from cutscene title, pause and death screens. `download_fonts.py` validates TTF magic/size, writes an SIL OFL notice, and is called warn-only by `build_windows.py`. Adaptations: patch contexts had drifted line numbers and one bad `_row_font` hunk was rewritten; `download_fonts.py` fetched all three faces successfully. Gates: download + `--check`, `compileall`, `ae_normalize`, `ae_text_check` (21/21 fit), `ae_api_snapshot check` (+0/-0), `check_boundaries` (0 E, W1 106), `smoke --fast`, `preview_mission_complete.py` (9 dossiers OK, PNGs visually checked) - all OK. Main-menu visual check is interactive (`python acaristan.py`), left to the owner.

**PREVIOUS (2026-11-30): Frozen-EXE same-PC self-join block** - files: `net/protocol.py`, `ui/match_screen.py`, `tools/smoke_test.py::check_exe_blocks_same_pc_self_join`, map §16/§17 + this status. Source runs keep zero-friction self-match; `sys.frozen` (PyInstaller-owned, not `ACA_DEV`/CLI) gates all blocking. Client rejects own loopback/LAN join targets up front with status "cannot join a match hosted on this PC" (painted red), and the private-target -> 127.0.0.1 retry is source-only. Host announces a 16-char anonymised SHA-256 machine tag `m` in the join packet and kicks peers whose tag is missing or matches its own, so two EXEs cannot corrupt shared save_data.json/profile.json; bore/playit tunnel friends on other PCs still pass. The corrected `_promote_pending_peer` test is `if not peer_machine or hmac.compare_digest(...)` (reject missing/same, not different). New smoke check covers source loopback allow, frozen client target rejection (loopback/localhost/room code), frozen host rejection of same/missing tag and acceptance of a foreign tag. Adaptation: supplied patch contexts had drifted backticks/blank lines and were rebuilt against the tree; the user's inverted condition was replaced with the corrected block before applying. Gates: `ae_normalize`, `compileall`, `check_boundaries` (0 E, W1 106), targeted smoke, `smoke --fast` all OK; `host_left_ends_session` flaked twice (inherent single-frame watchdog race, passes on rerun). Release rebuilt with `build_windows.py --clean`: both EXEs in `dist\Call of Acaristan\` regenerated successfully.

**PREVIOUS (2026-11-29): Option A - HMAC-SHA256 integrity seal on the profile wallet** - files: `core/profile_store.py`, `tools/smoke_test.py::check_profile_wallet`, map §16/§17 + this status. Every save writes a canonical signed subset of the profile plus a 64-hex `sig`; `load()` verifies with `hmac.compare_digest` and resets to `_fresh()` on a missing/bad seal. Normalization moved out of `load()` into `_normalize()` and is shared by load/save/write, so hand-edited values still clamp and unowned gear is still restricted in memory; the `.bak` fallback for a corrupt primary is unchanged. `check_profile_wallet` now pins the 64-char sig on disk, in-memory clamping, reset of an unsigned tampered file, `.bak` recovery of the pre-tamper wallet, and rejection of forged balance/owned edits that reuse the old sig. Consequence: unsigned legacy `profile.json` files are treated as invalid and reset once; all later writes are sealed. Gates: `ae_normalize`, `compileall`, `check_boundaries` (0 E, W1 106), `unittest test_phase1_rng_imports` (4 OK), targeted smoke, full `smoke --fast` - all OK.

**PREVIOUS (2026-11-29): 3D weapon-skin + headgear overhaul (all 38 skins)** - files: NEW `ui/weapon_skins3d.py` (+ `engine3d/rig.py`, `ui/mp3d.py`, `game/fpv_meshes.py`, `game/fpv3d.py`, `ui/shop.py`, `core/appearance.py`, `entities/adornments.py`, `build/render_skins_after.py`, `_shots/skins_after.png`), map §16/§17 + this status. Root causes found from `_shots/skins_before.png`: portrait/outfitter camera yaw 200 showed the back of the skull (chest rig/face/visor hidden); headgear specs lacked balaclava/goggle/NVG/visor/crest geometry; `_finish_col` washed every gun into one hue and the pistol frame colour was being matched to the slide; `VM_TINT` cooled crimson skins into salmon-pink in FPV. Fix: front-facing defaults (22 body/head, 192 gun; shop spin same), new rig parts (balaclava shell/neck/ribs, goggle straps+tinted lenses, heavy-helmet ear armour+brow+NVG, cap visor/badge, beret band/crest, torso harness/camo, kneepads), one shared gun-space painter with Vandal slash/Arctic splinter/woodland stripes/Redline stripe/gold-ebony separation, and near-neutral FP tint for custom finishes. Adaptations: supplied appearance diff had two stale old-value lines (shotgun_synthetic, pistol_redline) so hunks were matched to tree text while keeping the intended new values; `ae_hold_check` still fails 5 pre-existing m5/m6 support holds (proved identical with the rig patch reverted) and one `host_left_ends_session` flake passed on rerun. Gates: `compileall`, `ae_normalize`, `check_boundaries` (0 E, W1 106), `ae_api_snapshot check` (+0/-0), `unittest test_faces3d` (pytest not installed; 6 tests OK), targeted appearance/outfitter/avatar/biribel/weapon-attached/m6-viewmodel/arena-shotgun/ak-rifle smoke, full `smoke --fast` all OK; `_shots/skins_after.png` rendered and visually checked.

**PREVIOUS (2026-11-29): MP bullet-range/hit + UDP latency root-cause fix** - files: `core/frame_pacer.py`, `net/{telemetry,udp_transport,udp_punch,match}.py`, `missions/{arena,arena_maps}.py`, `ui/{arena_view3d,match_screen}.py`, `tools/{smoke_test,mp_net_soak}.py`, map §16/§17 + this status. Bullets now reach across the 48-61 m maps (ranges 1200..4200 px, OTS convergence horizon 110 m, yaw kick folded into `_effective_yaw()`, post-move shot origins); prop colliders are stepped (sedan chassis+cabin, 0.48 m pine trunks, 0.84 m desks) so no invisible walls over cover; rewind window 12 -> 24 ticks and view._local_pos is synced before camera springs. UDP: dedicated `UdpEndpointWorker` select loop, lock-protected telemetry, lobby staleness 4 s with continuous pings, 60 Hz UDP-only snapshots + zero-sawtooth client clock (22 ms clean interp), multi-NIC STUN candidates with 0.08 s bursts/late-join refresh, and no perf_counter drift in `Pacer.wait()`. **Adaptations:** telemetry methods spliced after a context miss; soak harness disables direct candidate exchange (and UDP under `--block-udp`) so the impairment proxy still models latency; smoke rewind expectation 12 -> 24 and UDP worker threads excluded from LAN/playit route checks. Gates: `compileall`, `ae_normalize`, `check_boundaries` (0 E, W1 106), `ae_api_snapshot check`, `ae_text_check`, `unittest test_mp_udp_punch` (pytest not installed), `smoke --only mp,arena,match,udp`, plain/lag-shot/block-udp soaks, `smoke --fast`, `build/netfix_probe.py` all OK. Live two-window connection-card check (`mp_arena_duo.py`) is the owner's call.

**PREVIOUS (2026-11-29): single-folder two-EXE Windows build + frozen-path fixes** - files: `build.bat`, `tools/build_windows.py`, `launcher.py`, `src/launcher/window.py`, `src/core/config.py`, `src/audio/audio.py`, `src/game/art/_pack.py`, `src/ui/mp.py`, `src/missions/arena.py`, map §16/§17 + this status. `build.bat` now falls back to `py -3` and prints both EXEs; `build_windows.py` generates a two-Analysis PyInstaller spec with one `COLLECT` into `dist/Call of Acaristan/`: `Call of Acaristan.exe` (logo.ico) + `Call of Acaristan Launcher.exe` (launcher.ico), shared `_internal/`, root version/launcher configs, and bore.exe + playitd.exe bundled once. Build checks assert both EXEs, icons, Oswald.ttf, sfx/, music/. Frozen paths fixed: launcher ROOT/crash log, `_resolve_asset()` install-first fallback, engine asset/sprite resolver configuration + window icon in `core.config`, `_MEIPASS` scan order for sfx/alarm/music, `_pack.manifest_path()` fallback. **Adaptations:** E4 forced `config.py` to import `configure` through the `engine.assets` facade; `smoke --fast` exposed a pre-existing browser divider margin (32 -> 36) and hand-built `__new__` ArenaSims lacking `.defusal` (now `getattr`); a frozen entry module named `launcher` shadowed the `src/launcher` package, so a generated `build/_ca_launcher_entry.py` shim loads the bundled root CLI under an alias. Gates: `compileall`, `ae_normalize` (build.bat CRLF kept), `check_boundaries` (0 E, W1 106), `ae_api_snapshot check`, `smoke --fast`, `build.bat --clean` all OK; the built Launcher EXE `--check-only` ran clean from `dist\Call of Acaristan\` (no crash log). Interactive launcher window + game EXE launch are the owner's call.

**PREVIOUS (2026-11-29): baked FP weapon near-plane fit + 100% GPU-native SZ-84 blast** - files: `game/fpv_meshes.py`, `ui/defusal_anim3d.py`, `ui/arena_view3d.py`, map §16/§17 + this status. Root causes: the six baked Defusal FP viewmodels carried full buttstocks 4-7 cm from the eye (behind the near plane in ADS) and hard-coded receiver heights; and `GLRenderer.flush_to()` forces SDR + `bloom=0` whenever a CPU sprite callback is queued, so the previous `blast_sprites` detonation lost all HDR glow. `_fit_fpv_baked()` + Sutherland-Hodgman `_clip_mesh_z_ge()` now align the grip to origin, clip `z < -0.115`, measure real receiver/handguard heights, mount irons/optic on the measured rail and derive sight/hip/lhand from geometry (3P & Buy Menu untouched). Blast is now pure `add_dynamic`/particles: 13.5 m shockwave ring, 8 m geodesic fireball + mushroom cloud, magma crater, 16 shards, plus a bloom surge (0.28->0.82, knee 0.92->0.56), +7.5 deg FOV kick, `_fx.glow` halos and 190 GPU particles; `[V]` pill moved to `x_right=14, y_bottom=78`. **Adaptations:** two context hunks (`bomb_parts` prewarm, `_octa_lobe` replacement) missed because the supplied context omitted a docstring line and had drifted; finished via a marker-based splice script and re-verified zero CPU sprites. The prior `engine.render3d` blast-sprite re-export remains as harmless public API but is no longer used by the bomb. Gates: `compileall`, `ae_normalize`, `check_boundaries` (0 E, W1 106), `smoke --only arena,mp`, `build/fpv_nearplane_probe.py` (all six baked rigs ADS min-Z >= 0), `build/blast_probe.py` all OK. Visual screenshot review is the owner's call.

**PREVIOUS (2026-11-29): SZ-84 multi-layer detonation + seismic camera shake** - files: `missions/defusal.py`, `ui/arena_view.py`, `ui/arena_view3d.py`, `ui/defusal_anim3d.py`, `ui/match_screen.py`, `engine/render3d/__init__.py` + API snapshot, map §2/§16/§17 + this status. `_detonate()` now flags `_state_dirty` for an immediate `bs="exploded"` publish; `MatchScreen._play_events` forwards the event's `(d, e)` world position to `view.on_bomb_exploded()` with layered stereo explosion audio. `draw_world_bomb` renders the full 3.8 s multi-layer blast whenever `explode_age` is in range (even before a joiner's match_state flips `bs`): cached `engine.render3d` additive flash + ground spill, rising mushroom fireball cooling to soot, rolling dust skirt, ember-to-crater disc, 14 bouncing shards, 28 m flickering blast light; `bomb_parts()` prewarms so detonation has zero hitch. `ArenaView3D` adds a 1.7 s distance-scaled `_blast_shake` with multi-frequency XYZ rumble + pitch/yaw/roll tremor on OTS/FP/killed/spectator cameras, a cached concussion flash honoring flash_reduction/reduced_motion, and 44 GL sparks; 2D `ArenaView` gets a shake/particle fallback. **Adaptations:** the supplied `bomb_parts` hunk omitted its docstring line so `_bs.prewarm()` was inserted directly; the submodule import `engine.render3d.blast_sprites` violated boundary E4, so the four helpers were re-exported from `engine.render3d.__init__` and imported through the package, with `ae_api_snapshot record` (101 modules / 782 public names, +4). Gates: `compileall`, `ae_normalize`, `check_boundaries` (0 E, W1 106), `ae_api_snapshot check`, `smoke --only arena,mp`, `build/blast_probe.py` all OK. Visual detonation sheet / live duo check is the owner's call.

**PREVIOUS (2026-11-29): MP paper-player root cause - level shots were auto-headshots** - files: `missions/arena.py`, `ui/defusal_ui.py`, `tools/smoke_test.py`, map §5/§16/§17 + this status. `hitscan3d()` had a post-check promoting any hit above 1.40 m that was numerically closer to the 1.60 m head centre than the 1.15 m chest centre into `hit_zone = "head"` even when the ray missed the head sphere; combined with a chest sphere reaching 1.57 m, every dead-level shot at `EYE_H_3D = 1.48` became a 1.45x headshot. Removed the override, tightened `_SPHERES_3D` to head 1.66/0.16, chest 1.20/0.33, pelvis 0.74/0.28, legs 0.32/0.26 (zero gaps), and rebalanced damages for ~0.90-1.40 s body TTK (pistol 14, Supp 17, K-9 10, Fallow 8x8=64, KG-74U 12, OS-12 13, AK 16, Sniper 52 with 1.95x = 101 headshot, Field LMG 12, Tactical LMG 15), `HEADSHOT_MUL` 1.45 / helmet 1.18 (sniper 1.95). Buy-menu damage divisor /56 and helmet readout synced; smoke shotgun floor 80 -> 64. Direct probe confirms level = chest, +0.5-1.5 deg pitch = head, >1.82 m = miss. Gates: `compileall`, `ae_normalize`, `smoke --only arena,mp`, `build/mp_overhaul_probe.py` all OK. Live TTK feel check is the owner's call.

**PREVIOUS (2026-11-29): Multiplayer-only drop/swap + TTK + true aim-climb overhaul** - files: `game/fpv3d.py`, `missions/arena.py`, `missions/defusal.py`, `net/match.py`, `net/protocol.py`, `ui/arena_set3d.py`, `ui/arena_view.py`, `ui/arena_view3d.py`, `ui/defusal_ui.py`, `ui/match_screen.py`, map §5/§16/§17 + this status. No mission or `src/engine/` files touched. Joiner plant/defuse now integrates `act_u` at 60 FPS from `BEV_PLANT_START`/`BEV_DEFUSE_START`, phase-syncs gently to the host's 2 Hz state, and cancels instantly on the new `BEV_ACTION_CANCEL = 14` / E-release / death / round end. `[G]` drops the active weapon (or the SZ-84 when holding only the pistol) with wall-safe placement, 0.67 s regrab grace, round-long Defusal drops and a 24-drop cap; tap `[E]` swaps the nearest floor gun within 1.4 m; host publishes `match_state` immediately via `_state_dirty`. `dr`/`pu` wire flags are omitted when unused, deduped per input seq, and protected from coalescing. MP damages lowered across all ten guns (TTK ~0.45-0.80 s), `HEADSHOT_MUL` 1.75 -> 1.55, helmet 1.25, sniper still 1-tap, armor soak clamped. `_MP_RECOIL` adds per-weapon climb/yaw kick/spray escalation with 35% recovery that manual mouse-pull absorbs; `on_shot(recoil_scale=, burst_k=)` defaults keep Story Mode identical. **Adaptation:** one `make_input` hunk was misplaced by the context applier into `make_action` (duplicate block) - removed the duplicate and inserted the flags into the real `make_input`; wire roundtrip re-verified. Gates: `compileall`, `ae_normalize`, `check_boundaries` (W1 106), `ae_api_snapshot check` (101 modules / 778 names, +0 -0), `ae_text_check`, `smoke --only arena,mp`, `build/mp_overhaul_probe.py` all OK. Live two-window duo sanity check is the owner's call.

**PREVIOUS (2026-11-29): SZ-84 articulated plant/defuse + KRAPNET Tactical Armory** - files: rewritten `tools/ae_import_bomb.py`, `ui/defusal_anim3d.py`, `ui/defusal_ui.py` + rebaked `game/content/meshes/sz84_bomb.mesh.json`; `game/fpv3d.py` right-hand fix + `defusal_camera_offsets()` and the four `ui/arena_view3d.py` FPV-kneel/TPV-IK hunks were already present in the tree; map §5/§8.2/§16/§17 + this status. Root causes: GLB was imported with +Z toward the viewer (open lid blocked keypad, LED detection hit the red guard) and welded rigid; import now mirrors glTF +Z to engine3d -Z with winding flip, grounds from `case_base`, and clusters 8 independent groups with `meta.part_faces`/`pivots`/12 `keys`/`lid_closed_deg` -102.25 (957 v / 1416 f, 0.38 m span). `bomb_rig_state()` is the one choreography source for FPV (shoulder-anchored cached forearms, physical keypad typing 4471742+ENT, guard/lever/dial/wire) / TPV (`solve_arm` onto live case, wire-snips with Kit) / world bomb (live defuse animation + multi-lobe fireball/smoke/shards/scorch). Buy menu is a 3-panel Field Requisition console with cached 3D weapon silhouettes, 5-bar live inspector + comparison deltas, active loadout, economy forecast, phase-synced progress; `draw_buy_menu` rect contract unchanged. **Adaptation:** supplied `_build_action_hands` used undefined `l_slv`/`r_slv` locals, corrected to `l_sleeve`/`r_sleeve`. Gates: `ae_import_bomb`, `compileall -q src tools`, `ae_normalize --changed`, `check_boundaries` (W1 106), `ae_text_check`, `smoke --only arena,mp`, `build/defusal_probe.py`, `build/defusal_overhaul_probe.py` all OK. Owner still needs to eyeball the in-game contact sheet / live duo playtest.

**PREVIOUS (2026-11-29): CS2 Bomb Defusal (exclusive 2 maps, buy menu, animations)** - files: new `tools/ae_import_bomb.py`, `missions/defusal_maps.py`, `missions/defusal.py`, `ui/defusal_anim3d.py`, `ui/defusal_ui.py` + baked `game/content/meshes/sz84_bomb.mesh.json`, and edits across `core/surfaces.py`, `net/protocol.py`, `missions/arena_maps.py`, `missions/arena.py`, `ui/mp3d.py`, `game/fpv_meshes.py`, `game/fpv3d.py`, `ui/arena_set3d.py`, `ui/mp_arena_bg3d.py`, `ui/arena_view.py`, `ui/arena_view3d.py`, `ui/multiplayer_style.py`, `ui/match_screen.py`, `tools/check_boundaries.py`, `tools/smoke_test.py`, map §5/§8.2/§16/§17/§18. Third exclusive mode: 2 English maps (`north_customs`, `press_house`), FT5 with halftime swap, pistol R1/R5, 5 s freeze, 3:00 clock (most-alive win / equal-alive draw), hold-E plant (3.5 s) / defuse (6 s, 3.5 s kit), 40 s fuse, full buy economy + six new GLB guns (Tactical LMG tuned superior to Field LMG), baked SZ-84 charge with procedural fallback, FPV + TPV plant/defuse animations, sniper scope. **Adaptations beyond the supplied patch:** `ae_import_bomb.py` rewritten for the current `ae_import_k93d` API (`_scan` yields index triples; `_cluster` needs the resolved 5th colour item); `arena.py` re-exports `maps_for_mode` (`MatchScreen.maps()` and the probe need it); boundary W1 101 -> 106 for five expected ui->missions edges; smoke's weapon-pickup loops scoped to the five FFA/TDM maps (Defusal buys instead), and two stale relay-UI assertions adjusted for the pre-existing real-only monitor + STUN DNS thread. The supplied 14-bit `pack_wound`/`unpack_wound` hunk was missing from the transcript and applied separately; a 10-weapon wire roundtrip pins it. Gates: `ae_import_bomb` (850 v / 1338 f / 0.42 m), `compileall -q src tools`, `ae_normalize --changed`, `check_boundaries` (W1 106), `ae_text_check`, headless Defusal probe (map pool, spawn LOS, BFS, economy, 1v1 draw, OTS/FP draw), `smoke --only arena,mp` all OK. Live two-window plant/defuse playtest is the owner's call.

**PREVIOUS (2026-11-29): Real-only KRAPNET monitor + 3D matchmaker** - files: new `ui/mp_arena_bg3d.py`, `net/discovery.py` LAN beacons, `ui/arena_set3d.py` preview rig, `ui/multiplayer_style.py`, `ui/mp.py`, `ui/match_screen.py`, `app.py`, `tools/test_multiplayer_ui.py`, `tools/check_boundaries.py`, map §16/FILE_INDEX. `ui.mp` rebuilt real-only (no fake servers/DMs/chat); UDP-27018 LAN broadcaster/scanner gives one-click room joins and an honest quiet-frequency state; ZARYA-86 monitor + frosted glass + Oswald/mono + HOST/JOIN tabs/PASTE; 3D flythroughs, thumbnails and operator turntable isolated in `mp_arena_bg3d`. **Adaptations:** `profile_store.equipped()` replaces non-existent `equipped_appearance()`; test needs `src/` sys.path bootstrap; `draw_lobby` restored to original `ui._action`/`ui._font`/roster contract (reconstruction called missing `ui.score_limit()`); compatibility aliases kept for `ui/__init__.py`; smoke fake-server assertion inverted; W1 baseline 99 -> 101; two files normalized to LF. Fast gates only per user request: `compileall -q src tools`, normalize (4 pre-existing CRLF files, none touched), boundaries (101), `ae_text_check`, `test_multiplayer_ui.py` 5/5, headless 3D backdrop/thumbnail/turntable probe OK; full smoke deferred. Visual multi-map check is the owner's call.

**PREVIOUS (2026-11-29): P2P UDP hole-punch + TCP wire/stutter fix** - files: new `net/udp_punch.py` + new `tests/unit/test_mp_udp_punch.py`, `net/protocol.py` (`T_UDP_CAND`, 8-candidate codec), `net/match.py` (`INPUT_STALE_SECONDS` 0.45), `net/telemetry.py` (`reset_rtt`), `ui/match_screen.py`, map §16/FILE_INDEX. Live-socket RFC 5389 STUN + TCP candidate exchange punches past bore/playit; `SIO_UDP_CONNRESET` disabled; ping/pong ride UDP and RTT EMA resets on switch. Wire gets 32 KB SNDBUF, priority insertion, host end-of-frame flush, chat via `other.wire`, slower room-state, `MAX_SLOW=4`, jitter-adaptive interp delay + PLL clock. **Adaptations:** test needed the standard `src/` sys.path bootstrap; client now activates `_udp_active` on the authenticated `T_UDP_ACK` (lobby emits no later UDP snapshot) and seeds `_udp_last_snapshot` so the 1.5 s watchdog does not undo it; `net/match.py`/`net/telemetry.py` normalized to LF. Fast gates only per user request: `compileall -q src <test>`, `ae_normalize --changed` OK (4 pre-existing CRLF files, none touched), `check_boundaries` W1 99, targeted `unittest` 6/6 OK, `sync_arch_map --check` OK. Full smoke and real bore.pub two-window playtest deliberately skipped - owner's call.

**PREVIOUS (2026-11-29): Option 1 five-theatre footprint/asymmetry overhaul** - applied across `missions/arena_maps.py`, `missions/arena.py`, `core/surfaces.py`, `ui/arena_set3d.py`, `ui/arena_view3d.py`, `ui/arena_view.py`, `tools/smoke_test.py` + map §16. All five arenas grow to 48-58 m with distinct asymmetric templates (yard 36x24, crossfire 36x20, foundry 34x26, fallow 34x26, marble 30x24); new `MAP_PROPS` kinds `pitched_roof`/`gantry`/`pine`/`fire_barrel`/`press_machine`/`column`/`portrait`/`watchtower` each get a mesh builder in `arena_set3d`, plus regional wall materials, rezoned floors, Marble Hall coffered skylight + chandeliers, wider fog, sun shadow 30 m, nameplate LOS 44 m, `LAMP_GAP` 7, fire-barrel light pools, static key `mp_arena3d_v7`. Weapon ranges 820/1150/700/440 and gunshot audible/far 2100/760 px. **Two adaptations beyond the supplied diff:** supplied `ARENA_FALLOW` row 4 col 3 was `#`, sealing spawn 1 in a 12-tile corner alcove - now `^` (barn doorway) so all 5 maps pass zero-spawn-LOS + BFS reachability; `smoke_test.check_arena_weapons_and_pickups` sized vehicles by `tw` alone, so the yaw-90 foundry `car_m2` (tw 1.25 / th 2.55) failed - now checks `max/min(tw, th)`. Gates: `compileall -q src tools`, `ae_normalize --changed` OK (4 pre-existing CRLF files, none touched), `ae_text_check`, `check_boundaries` (W1 99), 5-map geometry/LOS/BFS probe, OTS/FP/2D draw probe on GL + software, `smoke --only arena,mp`, `smoke --fast`, full `smoke_test.py` all OK. Live `--dev-mp-host --mp-map <yard|crossfire|foundry|fallow|marble>` visual walk is the owner's call.

**PREVIOUS (2026-11-29): Authoritative 3D remote-shot feel (`EV_SHOT=9`) + spatial gunfire** - the supplied patch was already present in the working tree; every hunk was verified against the code, then the map/index were synced. `net/protocol.py` adds EV_SHOT=9 (`a` shooter, `b` `pack_shot(wpn, y_m, hit)`, `c` `pack_pitch(deg)`, `d/e` exact impact px) + pack/unpack codecs; `missions/arena.py::_shoot` emits one per 3D shot only (3D endpoint, base pitch, `any_hit`). `ui/match_screen.py` consumes it on clients (host skips its own), stamps `_remote_shot_ev_seen[pid]`, feeds `set_remote_pitch` + `on_remote_shot` with authoritative data; the `F_FIRING` fallback `_local_trace_3d` (pitch 0) only runs when no EV_SHOT arrived within 0.5 s; 2D stream/tests untouched. `ui/arena_view3d.py::on_remote_shot` no longer calls `ArenaView.on_remote_shot` (its 2D `_bolts` played unpanned, full-volume concrete/flesh impacts for every shot on the map): one spatial `audio.play_3d` gunshot, weapon-matched via `AR.weapon_stats`, attenuated by distance/occlusion through `_tall_los_walls`, plus a 1.2 s remote pitch pose; tracers/impacts use the exact 3D endpoint, so `+` cover/floor hits no longer spawn phantom blood mist at the local camera. Smoke pins codec + downward-cover block; map §16 gained a remote-shot feel contract and FILE_INDEX line counts were regenerated. Gates: `compileall src tools`, `ae_normalize --changed` (dry), `check_boundaries` (W1 99), `smoke --only arena,mp` OK, `smoke --fast` OK, `sync_arch_map --check` OK. Live split-screen duo playtest is the owner's call.

**PREVIOUS (2026-11-29): Arena prop scale/collision + semi-auto pistol** - `missions/arena_maps.py` re-authored all five baked vehicles with yaw aligned to their E-W footprints and real-world tw/th/h (krap_van 2.60x1.15x2.55 yaw0, truck_m7 3.00x1.26x2.85 yaw-6, car_m2 2.55x1.25x1.52 yaw172/0, m3_van 2.62x1.45x2.55 yaw180, tractor_m7 2.26x1.49x2.50 yaw12), fixing `arena_set3d.rot_side` shrink and visual/hitbox mismatch. Yard/Marble workstations and Fallow well posts are solid colliders; `arena_set3d._well_roof_mesh` widened to match; 2D `hitscan` and `MatchScreen._local_trace` include prop rects; `ArenaView3D._tall_los_walls` blocks nameplates behind >=2 m solid props; static key `mp_arena3d_v6`. Pistol is semi-auto via `"semi": True` + `fire_latch` rearmed on release. Smoke pins these invariants and adds explicit release inputs (MatchSession repeats held state). Gates: `compileall src tools`, normalize, boundaries (99), 5-map probe, `smoke --only arena,mp` OK. Visual `--dev-mp-host` spot-check is the owner's call.

**PREVIOUS (2026-11-28): Five-handcrafted-arena multiplayer overhaul + MP setup UI** - new `missions/arena_maps.py` (5 headless maps `# + = ^` + spawns/pickups, title/subtitle tables, merged wall/cover/window/canopy/prop rects, `prop_boxes_3d`, `is_canonical_map`) and `ui/arena_set3d.py` (per-map THEMES, textured floors/walls, embrasures, canopies, baked vehicles/boxcars/well/workstations, skylines, snow/rain, pickup props). `missions/arena.py` re-exports the map surface and gains TDM first-to-25 + 60 s overtime, assists, streaks, LOS/anti-revenge spawns, protection cancel on fire, finite per-weapon reserves/mags with anti-hijack pickups, 15 s corpse drops, two-ring Fallow 12 core, windows/props in `hitscan3d`; `net/protocol.py` adds EV_STREAK=7 / EV_ASSIST=8 and overtime/reserve/armour/assists/streaks; `core/surfaces.py` maps footstep materials per arena; `ui/arena_view3d` delegates set baking to `arena_set3d` (key `mp_arena3d_v5`), `ui/arena_view`/`match_screen` render grounded titles, reserve/armour and K/A/D columns; `ui/multiplayer_style.py` gets a 2-row theatre selector, blueprint + Theatre Brief survey, mode cards and separated host/join panels. **Adaptations beyond the supplied patches:** crossfire row8 c4/c18 + row9 c16 and foundry row9 c12 / row11 c16 tiles were changed so all 5 maps pass zero-spawn-LOS + BFS pickup reachability (the supplied grids failed); elided `_build_set`/`_crate` diff bodies were reconstructed by delegating to `arena_set3d`; `draw_weather` needed 4-tuple line specs for `add_lines3d`; `fpv3d` K9 extra branch wrapped the shared tail in `else:` (otherwise `UnboundLocalError`); `entities/player.py` K9 2D reload loop variable renamed `u`->`ku` (it shadowed the pen colour); `check_boundaries` W1 baseline 94->99; smoke expectations updated for new yard lane, synthetic sim `dropped_pickups`, 6-column standings, dynamic payout, detached reload hand, reduced_motion getattr and the 33 s train frame budgets. Gates: `compileall`, `ae_normalize`, `ae_text_check`, `check_boundaries` (99), `sync_arch_map --check`, full `smoke_test.py` **SMOKE TEST: OK**; 5-map LOS/BFS probe, 3D GL+software and 2D draw probes, MP entry/lobby overflow probe all OK. Live `python tools/mp_arena_duo.py` playtest is the owner's call.

**PREVIOUS (2026-11-28): K-9 two-magazine reload overhaul (new `game/k9_reload.py`, `game/fpv_meshes.py`, `game/fpv3d.py`, `m6/yard3d.py`, `ui/mp3d.py`, `ui/arena_view3d.py`, `cutscenes/m6world3d.py`, `m1/draw3d.py`, `entities/player.py`, `entities/weapon_rig.py`, `tools/smoke_test.py`, map)** - Applied the supplied patch. `k9_reload.measure_mag()` derives the tilted axis/grip from `k93d.mesh.json` `meta.mag_faces`; `reload_state(p, dry)` owns both mag trajectories and bolt/hand cues; `apply_rig_reload_pose` + `draw_k9_in_slot` drive slot-16 rigs. FP: `fpv_meshes` exposes `mag_axis`/`mag_grip` and `extra=mag`; `_solve_reload(rig, bundle)` cants the gun left-side-up, strips the spent mag, carries the fresh mag from the pouch in the articulated left hand, racks the blue charging handle on dry reloads, and rotates both mags about the measured grip pivot. OTS: `yard3d._k9_split_asset`/`_draw_k9_part` (GL pack + software path) drive Biribel's IK through old mag -> pouch -> fresh mag -> handle; `mp3d.k9_split` + `arena_view3d` render detached mags for local/remote MP with Outfitter finishes preserved. 2.5D/2D: `m1/draw3d._body` uses `STATE.is_reloading`/`reload_timer`, `m6world3d.hum` gains `"nomag"` (`|k9_nomag` GL key), `player.py` detaches the 2D left arm, `weapon_rig.draw_k9` draws both sticks + bolt stroke. **One adaptation beyond the diff:** the current `fpv3d` had a shared `e_cols`/`parts_draw` tail for non-K9 rigs; the K9 branch now wraps that tail in `else:` so `e_org` is always bound (caught by an FPV `compute_frame` probe - otherwise `UnboundLocalError`). `smoke_test.mp_host_and_portmap` uses `getattr(STATE, "reduced_motion", False)` so scoped `--only` runs no longer assume an earlier check created the attribute. Gates: `compileall -q src`, `ae_normalize --changed`, `check_boundaries` (W1 94 = baseline), `smoke_test --only m6,m5,m3,mp,arena` **SMOKE TEST: OK**. Probes: FP `_solve_reload`/`compute_frame` and yard OTS draw at 5 progress points for dry + tactical (software and GL) all OK; `mp3d.k9_split` 2028 body / 192 mag faces; `nomag` rig cache key verified. Interactive `python acaristan.py --dev-mission6-yard` (V toggle, both reload types) is the owner's call.

**PREVIOUS (2026-11-28): M6 train shootout 3-act overhaul (`missions/m6/train_combat.py` new, `train3d.py`, `m6_audio.py`, `tools/smoke_test.py`, map)** - Applied the supplied ~33 s three-act fight + atmosphere patch. `SHOT_AT` 23 -> 33; 14-slot `_GUARD_SLOTS` (doors -> truck/flare -> horn/boarding) + 4 `reserve` Guards (`MAX_LIVING` 5, `RESERVE_CUTOFF` 26.5); retimed `_V_KEYS`/`_LINES`; truck Act II (`TRUCK_START_T` 8.4 / `TRUCK_STOP_T` 12.2); A/D lateral cover + C/Ctrl/S crouch (ADS/fire blocked when ducked); viewmodel sway/cover tuck/barrel smoke; `set_sun_shadow`, retuned lights, two-band blizzard, dual-layer tracer bolts. `train_combat.TrainCombatProps` owns destructible fuel drums (blast damage + burning wrecks), shootable lamps/headlights, crimson flare, searchlight, steam, cover-hit FX, extra lights/pools, world drawing, Volkov HUD; `truck_mesh_detailed`/`fuel_drum_mesh`/`draw_cover_barricade` are its assets. 8 new `m6_*` cues (`barrel_boom`, `flare_pop`, `train_horn`, `steam_hiss`, `cover_hit`, `heavy_shot`, `marksman_crack`, `glass_pop`) + matching `M6TrainAudio` methods. **Two divergences preserved from the patch base:** `HIT_AT = SHOT_AT + 1.45` (kept, with `_V_KEYS` step key at `SHOT_AT + 0.85`) and `_light(..., failed=False)` with `light_gain = 2.2 if (final or failed) else 2.35`; K93D viewmodel untouched. **Smoke:** `m6_train_redeploy_after_death` needed 132 -> 190 frames because line 1 now ends at 6.2 s (fixed in `tools/smoke_test.py`). `m6_train_death_beat` still FAILS at `tools/smoke_test.py:12305` (`assert 42.0 <= s["mean"] <= 170.0`, "face N outside the film bar at t=38.00"); verified it also fails on the unpatched tree (face 30 at 38.00), so it is pre-existing shot-2 cinematic framing, not this patch. Other `m6_train` checks + `compileall -q src` + `ae_normalize --changed` OK.

**PREVIOUS (2026-11-27): Exact 3D bullet holes + hit-accurate ragdoll impulses** - files: `src/net/protocol.py`, `src/missions/arena.py`, `src/ui/arena_gore3d.py`, `src/ui/arena_view3d.py`, `src/ui/match_screen.py`, map §16 + FILE_INDEX. `ArenaSim._shoot` now emits `EV_WOUND=6` (pack_wound/unpack_wound: y_m, zone, weapon in slot c; coords in d/e) for every landed 3D hit including each shotgun pellet; 2D wire unchanged. `MatchScreen._send_events` pre-scans EV_WOUND before EV_HIT/EV_KILL. `ArenaView3D.on_player_wound_3d` + `arena_gore3d.trace_body_wound` raycast the exact ray against live oriented `Humanoid._parts` triangles (closest-bone AABB fallback), store entry/exit holes in bone-local clipped UV bounds, and submit them via `submit_body_wounds` on layer 2 for live players and tumbling ragdolls (cleared on respawn) - no more `wound=2..3`/`head_wound` preset stains. Exact slot/ray/zone/distance/pellet power drive `DeathBody3D` -> `death3d.Fall` plus per-node `rag.apply_impulse`, with spurts/splats at the live wound position. **Three fixes needed beyond the supplied patch:** (1) `parse_events` used `float & int` (TypeError), dropping every event - now `int(float(ev[3])) & 0x7FFFFFFF`; (2) head-zone hits geometrically entering the upper torso mapped `hit_slot=1`, so authoritative `zone == "head"` / EV_HEADSHOT now force `hit_slot=2` for the skull impulse while the hole stays on the struck polygon; (3) two omitted hunks (zone mapping/pellet_scale in DeathBody3D and the non-destructive `on_player_kill_3d` context merge) were reconstructed from the call sites. Verified: `compileall`, `ae_normalize --changed`, exact-bone/ragdoll probe (`wound_count=3 slots=[1,14] lethal_slot=2`), EV_WOUND wire roundtrip (1.62/head/4), `sync_arch_map --check`, full `smoke_test.py` **fails only** at pre-existing `lag_compensation_real_network_path` soak (`last offset 0.0 px`; reproduces with the parser fix reverted), `smoke --fast` **SMOKE TEST: OK**. `check_boundaries` W1 104 > 93 baseline from earlier uncommitted work, 0 engine violations; this patch added no shared->mission import. Live duo playtest is the owner's call.

**NOTE (2026-11-28): OTS convergence / recoil / fire-alignment patch verified; smoke gate scoped** - the supplied patch (EYE_H/BOOM, effective_pitch, _converged_aim_with_point with leg spheres + short near ramp, camera pitch, cover resize, static key v4, obstruction marker, fire-edge-only convergence in MatchScreen) was already present on resume and verified hunk-by-hunk; three cosmetic lines were since retuned by concurrent bullet-hole work and were left untouched. No source re-application needed. Two verification findings: (1) the inline OTS probe at `_cam_kick=1.8` misses by ~8 mm because the recoil-lifted crosshair ray clears the head sphere and correctly converges onto the wall behind; it hits the head at kick<=1.0 - no aim-snap added, as that would contradict dead-on-crosshair. (2) Full smoke initially failed `lag_compensation_real_network_path`: `mp_net_soak.py` moves with 2D `K_s` and aims with the mouse, while Direct-3D maps `K_s` camera-relative and ignores the mouse, so the off-line condition never arises. Pinned only that subprocess to `ACA_MP_2D=1` in `tools/smoke_test.py` (soak tool itself unmodified). Bumped `check_boundaries` W1 93->94 for the concurrent `arena_gore3d -> m6fx3d` edge. Verified on the current tree: `compileall`, `ae_normalize --changed`, `check_boundaries` OK, full `smoke_test.py` **SMOKE TEST: OK**; inline CQB/kick probe hits head at kick=1.0. Map §16 updated.

**PREVIOUS (2026-11-27): MP 3D bullet/ring depth occlusion fix** - files: `src/ui/arena_view3d.py`, map §16. Root cause: `r.add_line3d(..., layer=3)` drops vertex Z in GL and encodes lines at 0.500, which passes over layer-2 walls/players, so tracers, spawn-protection rings and pickup respawn dials bled through cover; the baked SPAWN_PAINT floor frame also lingered after spawn. Fix: all tracers batch into one camera-facing emissive ribbon `add_dynamic` on layer 2; new `_add_floor_ring` emits layer-1 4-vert quads for both rings (spawn ring gated off while `aim_frozen`); removed SPAWN_PAINT and bumped static key to `mp_arena3d_v3`. Verified: `compileall`, `ae_normalize --changed`, full `smoke_test.py` OK; occlusion probe confirms layer-1 ring faces / layer-2 ribbon faces and no `add_line3d`; OTS+FP draw still OK on GL and software backends. Live wall-occlusion + spawn-mark check is the owner's call via `mp_arena_duo.py`.

**PREVIOUS (2026-11-27): MP Direct-3D movement speed calibrated to M6 Yard3D** - files: `src/missions/arena.py`, `src/ui/arena_view3d.py`, `src/ui/arena_fp3d.py`, map §16. Root cause: 2D constants (5.0/8.2 px/tick at K_3D=0.025 m/px) made 3D walk 7.5 m/s and sprint 12.3 m/s, above the 5.4 px/tick sprint-gait threshold. Fix: `MOVE_3D_MUL=0.45` applied in both `ArenaSim._step_player` and `Predictor._speed_for` when `F_LOCAL_MOVE`, `ADS_MOVE_MUL` 0.68→0.60; view gait/breath thresholds retuned (`/3.4` bob, sprint `>4.4`). Result: pistol walk 3.375 / ADS 2.025 m/s, OS-12 3.037 / 1.823, sprint 5.535; 2D speeds unchanged, host/predictor parity exact. Verified: `compileall`, `ae_normalize --changed`, full `smoke_test.py` OK, numeric speed probe (host + predictor + 2D unchanged). Live walk/ADS/sprint feel in OTS/FP is the owner's call via `mp_arena_duo.py`.

**PREVIOUS (2026-11-27): MP 3D muzzle/tracer geometry fix** - files: `src/engine3d/rig.py`, `src/ui/mp3d.py`, `src/ui/arena_fp3d.py`, `src/ui/arena_view3d.py`, map §16. Root causes: `_placements` hardcoded muzzle y=0.015, so OTS/remote flashes sat up to 15 cm below the real bore; `arena_fp3d.compute_frame` GL rotation columns c0/c1 had flipped `sp` signs vs `xform`, so every recoil kick sheared the GL viewmodel off its muzzle; tracers spawned in update() used the previous frame's muzzle and were zero-length on frame 0. Fix: `mp3d.gun_muzzle(rig)` returns cached exact 3D bore tips (pistol y=0.0477, OS-12 y=0.005, K9 y=0.1628, Fallow 12 y=0.090), `h._muzzle` published by `mp3d.hum`, `Humanoid._placements` uses the full R-transformed vector with the old scalar fallback retained; `loc_cols` signs corrected and `muzzle_world` from `gun_muzzle`; tracers are mutable rows anchored to the live muzzle on first draw with a min 16 ms step and an inverted-FP-streak guard. Verified: `compileall`, `ae_normalize --changed`, `engine3d_check` (worst pixel diff 5.71%), full `smoke_test.py`, `check_boundaries` (W1 93), `ae_api_snapshot` OK; numeric probe confirms exact bore tips, rig joint/fallback, GL rotation == xform under recoil, and visible frame-0 tracer. Live all-four-weapons OTS/FP duo playtest is the owner's call.

**PREVIOUS (2026-11-27): MP prediction desync fix (UDP reconcile + death/respawn)** - files: `src/ui/match_screen.py`, `src/missions/arena.py`, `src/ui/arena_view3d.py`, map §16. Root cause: UDP snapshots only fed `sess._accept_snapshot`, never `_reconcile_local`, so after a death (host freezes 180 ticks and respawns elsewhere) the client kept drawing/steering from the old death spot; TCP path had the same rewind exposure on duplicate/reordered snapshots. Fix: both transports now call `_reconcile_local` once under a shared wrap-safe "newer tick" guard (`_latest_snap_tick is None`, equal, or `sess._seq_after`); `_start_playing` clears `_client_tick`/`_latest_snap_tick` on join. `Predictor.push` no-ops while dead and `reconcile` clears `pending` on either side of a death/respawn transition, so death-screen inputs never replay from the new spawn. `ArenaView3D._draw3d` now sets `_respawn_remote` (the field `ArenaView._draw_remote_respawn` reads), restoring remote "BACK IN N" tags in 3D. Verified: full `smoke_test.py` OK, `compileall`/`ae_normalize`/`check_boundaries` (W1 93)/`ae_api_snapshot` OK, direct probes: stale UDP tick ignored + fresh tick reconciles once, dead predictor ignores pushes and adopts new spawn with empty pending. Live UDP duo playtest (kill client, wait 3 s, compare spawns) is the owner's call.

**PREVIOUS (2026-11-27): Direct 3D MP arena (OTS + V→FP) with additive wire flags** - files: `src/net/protocol.py`, `src/missions/arena.py`, `src/ui/arena_fp3d.py` (new), `src/ui/arena_view3d.py` (2.5D → direct 3D), `src/ui/match_screen.py`, `src/app.py`, `tools/check_boundaries.py` (W1 baseline 89→93), `docs/ARCHITECTURE_MAP.md` §16. Wire adds `F_LOCAL_MOVE`/`F_ADS`, optional `p` pitch (`_clamp_pitch`), `EV_HEADSHOT=5`; 2D clients/bots omit all. `arena.py` adds `build_cover`, `_collide_f` camera-relative `step_move`, `ADS_MOVE_MUL`, `hitscan3d` (head/chest/pelvis/legs spheres + wall/cover/floor), `shots_3d`, predictor `local_move`/`ads`. `arena_view3d` is a ground-level M6/M7 OTS renderer (wall-safe boom, wall-tuck, ADS, crosshair convergence) with live FP on `V` via `arena_fp3d` (4 rigs, Outfitter finishes/sleeves, K9 holo reticle, bore flash), GL HDR/bloom/LUT/wetness/sun-shadow + software fallback. `match_screen` owns pointer grab (`_sync_grab`), RMB ADS, V toggle, once-per-frame `tick_3d`, 3D input/shot wiring, damage arcs; ungrab on teardown/app exit. `ACA_MP_2D=1` still returns 2D `ArenaView`. Verified: full `smoke_test.py` + `--fast` OK, OTS/FP draw probes on GL + software OK, input/grab probe OK, mechanics probe (headshot EV + shots_3d) OK, `ae_normalize`/`ae_api_snapshot`/`check_boundaries` OK. Interactive host+duo playtest is the owner's call.

**PREVIOUS (2026-11-27): K93D replacement model import & consumer update (`tools/ae_import_k93d.py`, `k93d.mesh.json`, `K93D_reticle.png`, `train3d.py`, `yard3d.py`, `mp3d.py`, `engine3d/hold.py`, `m6world3d.py`, map/FILE_INDEX)** - Re-imported the replaced `assets/3D/K93D.glb` (`VX9_LowPoly_SMG`, 2320 raw tris, 11 PBR materials, `-Z`-facing):
- **Importer (`tools/ae_import_k93d.py`)**: detects `-Z`-facing barrel (`Comp_Bore`) and mirrors Z (`flip_z=True`) with triangle winding flip so outward normals, right-side ejection port (`+X`), and left-side charging handle (`-X`) match `engine3d` gun space; clusters body and magazine separately (`_cluster_by_group`, `--cell 0.0005`, `--scale 1.28`) to **2220 faces / 2778 verts** (192 `mag_faces`); maps the 11 PBR materials (skipping `Mat_OpticLens` & `Mat_OpticReticle`); generates the matching red EOTech holographic `assets/3D/K93D_reticle.png`; emits full landmark `meta` (`muzzle`, `sight`, `glass_size`, `grip`, `fore`, `guard`, `butt`, `port`, `magwell`).
- **Consumers**: rebuilt first-person viewmodel hands in `m6/train3d.py` (`_vm_asset_hands`, `_vm_tapered_limb`, `_vm_box_rot` — articulated gloved hands + Guard coat forearms gripping the pistol grip and stubby vertical foregrip), removed legacy `[E]`/`Space`/`Enter`/`H` shootout skip bindings & `[E] SKIP` prompt from `m6/train3d.py`, inset `Holo_InnerBezel` 10% in `tools/ae_import_k93d.py` to eliminate holo-hood Z-fighting, updated third-person IK landmarks in `m6/yard3d.py` (`K9_GRIP/FORE/GUARD/MAGWELL/PORT/SIGHT_Y/BUTT_Z`), `engine3d/hold.py` (`GRIPS["k9"]`), `ui/mp3d.py` (`K9_GRIP`), and set `h._muzzle_z` for K9 rigs in `cutscenes/m6world3d.py`. Visually inspected 4-angle turntable, `K93D_reticle.png`, Train3D hip/ADS/reload + close-up holo/hands studio view, and Yard3D third-person ADS.

**PREVIOUS (2026-11-27): M6 playable 3D (`yard3d` + `train3d`) ghosting, GPU fast-path, camera, and visual overhaul (`gl_sprites.py`, `m6fx3d.py`, `m5fx3d.py`, `m6world3d.py`, `m6/train3d.py`, `m6/yard3d.py`, map/FILE_INDEX/cerebrum)** - Fixed the permanent 35% double-vision camera-shake ghosting, killed bloom, 2x frame-time overhead, whip-turn arm break, and flat lighting in M6's playable 3D scenes:
- **Zero permanent ghosting (`train3d._renderer`, `_snapshot_for_blend`)**: comparing `(r.w, r.h)` against `buffer_size()` after `perf_governor` called `set_active_scale(<1.0)` caused a per-frame `resize()` AND permanent 35% `_resolution_blend` double-vision ghosting on every camera turn; now compares against `(r._tex_w, r._tex_h)` and passes `resize=False` to `perf_governor.apply` (matching M7/M8).
- **Zero CPU sprite fallbacks (`gl_sprites.py`, `m6fx3d.py`, `m5fx3d.py`, `m6world3d.py`, `train3d._smoke`)**: added `{"kind": "noop"}` for off-phase/sub-threshold beacons/glows/flashes/haze and `_gl_surf` for `cig_smoke`/`_smoke`/`breath`. Restores full HDR + GPU bloom (`cpu_items: 0`, `bloom_killed: False`) across `M6_train` (`8.8 -> 5.66 ms`), `M6_yard` (`7.6 -> 6.57 ms` with real cast shadows), and `M8_flight`.
- **Yard3D camera, IK, and lighting (`yard3d.py`)**: pulled `BOOM` to `(2.85, 0.84, 0.14)` / `BOOM_ADS` to `(1.95, 0.62, 0.12)` with pure `_update_boom` smoothing, clamped hip lag (`<= 36 deg` on rapid whips so arm IK stays clean), enabled `light_albedo=True`/`light_gain=1.85` (stops sodium lamps turning Biribel's dark coat tan), lowered flat `ambient=0.44, sky=0.30` to moody `ambient=0.28, sky=0.12`, added `char_pop=0.24`, GL `set_sun_shadow`, and lifted distant skyline albedos off pitch black.
- **Train3D controls & atmosphere (`train3d.py`)**: added real relative FPS mouse look (`_grab(True)` + `MOUSEMOTION` `event.rel`, preserving `mouse=(mx, my)` override for deterministic tests) with zero ADS center-yank, removed 2D `draw_scanlines`, enabled `light_albedo=True`, `wetness=0.28`, `height_fog`, and `char_pop=0.22`.

**PREVIOUS (2026-11-27): Mission 7 well canopy & farmyard roof grounding (`cutscenes/m7world3d.py`, `missions/m7/raid_world.py`, map/FILE_INDEX)** - Fixed the floating corrugated tin roof over Bodi's farmyard well (and matching unframed lean-to tin roofs on the farmhouse porch and fuel shed):
- **Root cause**: `m7world3d.well_frame()` built only the two vertical posts and the horizontal crossbeam (`y=2.30`), while the pitched tin panels (`WELL_TIN` / `raid_world._TIN_PTS`) hovered from `y=2.30` at `z=±0.7` up to `y=2.80` at `z=0` with 44 cm of empty air above the crossbeam and no rafters, king-posts, or purlins connecting them.
- **Fix**: added gable king-posts, sloped rafters (`rot_x(±ang)`), a ridge beam, and eave purlins to `m7world3d.well_frame()`, lowered the overhanging tin eaves (`WELL_TIN` and `raid_world._TIN_PTS` `y=2.24..2.78`) so the sheets sit flush over the crossbeam and timber framing without poking through the top surface, and grounded the farmhouse porch and fuel-shed lean-to tin sheets with timber plates/rafters/gable fill. Verified in both static M7 scenes and dynamic `WellWreck` topple/tear-off during the raid.

**PREVIOUS (2026-11-26): Main Menu & Slot Select 3D KRAPNET Safehouse overhaul (`ui/menu3d.py` new, `ui/main.py`, `app.py`, map/FILE_INDEX)** - Replaced the static 2D `bg.jpg` + heavy left ink wall + top terminal bar / news ticker with a full-bleed live `engine3d` KRAPNET Relay 7 safehouse backdrop and Cinematic Noir smoked-glass tactical chrome:
- **`ui/menu3d.py`** (self-contained, 0 new W1 edges, `ACA_MENU_2D=1` 2D fallback + software fallback): bakes the rain-swept Acaristan bunker room (concrete/stucco/brick, casement window + outside brutalist skyline & Broadcast Tower, layer-1 window-occluded 3D rain, Operations Desk with real `pc_zarya` + `monitor_crt`, `telephone_base`/`telephone_handset`, `pistol`, Black Notebook, 3 physical Operation Dossier folders, brass banker's lamp, Route 12 intel corkboard, east-wing Multiplayer Arena Bay with armed KRAP Blue vs Guard Red operators, live Blue-vs-Red Arena Radar display, `k93d`/`sniper_rifle` rack, `ammo_crate`/`medkit`/`molotov`/`moneystack`, and ajar west steel Exit Door with glowing red EXIT bulkhead sign & open peep-window cutout revealing a true-16:9 fourth-wall **Desktop Portal** via `set_extra_textures` displaying the player's real Windows desktop wallpaper via `SPI_GETDESKWALLPAPER`, real `~/Desktop` icons, live taskbar clock, and wallpaper-tinted doorway light spill). Biribel stands by the window in calm chiaroscuro lighting with outfit reacting to the active save slot (`OUTFIT_KRAP` vs `OUTFIT_GUARD`).
- **Hover-reactive camera stations (`ui/main.py`)**: smooth exponential camera/light/CRT cues per hovered menu item (`idle` establishing desk, `continue` close-up on fanned physical dossiers & pistol, `new` Route 12 corkboard & night skyline, `multiplayer` east-wing Arena squad & live radar bay, `settings` Zarya CRT displaying live glowing calibration sliders, gamma ramp & 5-band audio equalizer, `exit` ajar steel exit door & red bulkhead lamp). Preserves exact 5 button indices/names (`CONTINUE`, `NEW CAMPAIGN`, `MULTIPLAYER`, `SETTINGS`, `EXIT`), keyboard nav, and redesigned compact smoked-glass Operation File card with 8-mission progress track (`slot_progress_info`).
- **Cohesive Slot Select (`app.py` `draw_slot_select_screen`)**: renders smoked-glass dossier cards with 8-mission progress bars, route chips, and red overwrite edges directly over the live 3D desk camera (`station="slot_select"`, tracking `_slot_focus` across the 3 physical folders). Sub-screens (`MULTIPLAYER`/`SETTINGS`/`SHOP`) share `draw_menu_background(station=...)`.
- **Verified**: all 6 main menu stations + both Slot Select modes visually inspected on GL (`Failed: False`), software 3D fallback (`420x294`) and `ACA_MENU_2D=1` fallback verified, `compileall -q src` OK, `ae_normalize --changed` OK, `check_boundaries.py` OK (0 engine violations, W1 89 = baseline), `sync_arch_map --check` OK, `smoke_test.py --fast` **SMOKE TEST: OK**.

**PREVIOUS (2026-11-26): Opening intro & KRAP van 3D cutscene overhaul (`cutscenes/intro3d.py`, `cutscenes/van3d.py`, map/FILE_INDEX)** - Rebuilt the opening new-game narration (`core.cutscene1`) and KRAP van briefing (`core.cutscene2`) takes after visual audit:
- **`cutscenes/intro3d.py`**:
  - `intro_checkpoint`: replaced the boxy red-brick `_tanker_local()` + square box wheels with a full articulated FuegoTech semi-tanker (`_tanker_parts()`: sculpted crimson hood/cab, chrome radiator grille slats, recessed headlights, windshield/side windows/mirrors, twin chrome vertical exhaust stacks with diesel puffs, 16-sided brushed-steel domed tank with hoops/catwalk/manholes/rear ladder/crimson livery/`FUEGOTECH` decal, taillights, and 8 rolling 14-gon rounded wheels with rims/hubs), recomposed camera & barrier timing so the full checkpoint and approaching tanker stay framed across the shot.
  - `intro_ocean`: densified sea mesh (`SEA_N=64`, finer near `SEA_Z`) and replaced the abrupt emissive threshold with a smooth continuous sunset sheen/glitter ramp (eliminates giant checkerboard triangles).
  - `intro_city`: widened foreground shack keep-out around the nodding pumpjack, added practical streetlamp lighting, and upgraded `_towers()` with stepped crowns, spires, and clustered office window bands.
  - `intro_poster`: rebuilt `_poster_surf()` (96x128) with canonical `engine.anim.draw_character("president", ...)` portrait framed in an IPA propaganda medallion plus brick plinth/conduit detail.
  - `intro_graffiti`: repainted hero container in weathered pale steel with high-contrast white-haloed black MAG stencil + glowing red eyes + readable `MARU SEES YOU`, and moved the ribbed burning oil drum into the right foreground with live `F.fire` and embers.
  - `intro_convoy`: fixed steppe lighting (`clouds=0`, sun-side fill so KRAP vans show full detail instead of black silhouettes) and added roadside verges, fence posts, steppe scrub, and varied villager postures.
  - `intro_arrival`: recomposed wide 3/4 rain shot framing Biribel + duffel bag alongside the idling KRAP van (headlights/taillights/exhaust) and Acaristan skyline from `t=0`.
- **`cutscenes/van3d.py`**:
  - `van_interior` & `van_volkov_photo`: extended cabin forward (`z=-3.02`), raised ceiling (`y=2.26`), seated both Vasile and Biribel cleanly framed with full heads & zero cropping, dialed moody noir cabin lighting (no blown-out faces), added side gear racks/grab rails/thermos, and enriched scrolling night city windows.
  - `van_handoff_molotovs`: swapped stacked cube bottles for real baked 3D `molotov.mesh.json` (`_molotov_asset()`, unlit curved wick from `grp 0`, skipping lit flame `grp 1`) inside a slatted wooden crate.
  - `van_handoff_weapon` & `van_exterior`: added hinged open sidearm case lid/latches/9mm ammo box around `pistol.mesh.json`, and added cool flank fill + wet headlight reflections on `van_exterior`.

**PREVIOUS (2026-11-26): Hybrid 3D + 2D overhaul of all remaining 2D cutscenes (M0–M7)** - Upgraded all 54 active remaining 2D cutscene scenes under a hybrid architecture: big narrative scenes converted to `engine3d` (with `ACARISTAN_CUTSCENE3D=0` fallback to the original 2D renderers) and dossiers/UI/mechanical close-ups polished in 2D:
- **New/extended 3D takes**: `cutscenes/van3d.py` extended with 3D KRAP van cabin (`van_interior`, `van_volkov_photo`, `van_handoff_weapon` using real `pistol` asset, `van_handoff_molotovs`); `cutscenes/m2route12_3d.py` (owned by `missions/m2/meta.py`: `route12_checkpoint`, `route12_aftermath` with `fire3d`, `route12_broadcast`, `krap_door_kickin`, `seby_pickup_body/reach/raise` with 3D `os12_mesh`); `cutscenes/m3intro3d.py` (`cell_ceiling`, `cell_restraints`, `interrogation_room`, `monitor_broadcast`, wired via `m3cell.py`); `cutscenes/m3ending3d.py` (`m3_end_studio/cut/nation/booth_dark`, `m3_bcast_fail_studio/pa`, wired via `m3ending.py`/`m3broadcast.py`); `cutscenes/m4aftermath3d.py` (`m4_street_curfew`, `m4_city_curfew`, `m4_arrest_screen` clamped 0..14800 ms, `m4_maru_silhouette`, `m4_roof_dawn`, wired via `m4aftermath.py`); `cutscenes/m7goat3d.py` (all 5 `m7_goat_*` shots on the real `m7world3d` dawn farmyard with articulated 3D goats & snapping pen wire, wired via `m7goat.py`).
- **2D close-up/dossier/UI polish**: `cutscenes/engine.py` (`draw_volkov_dossier_overlay` using canonical `figure_kit` Volkov portrait), `cutscenes/route12.py` (`route12_black` reel-to-reel audio intercept, `route12_files`/`route12_mag_alert` warm lamp pools, `ipa_radio_chatter` oscilloscope + converging unit grid, `biribel_blackout` dragged hallway POV + radio), `cutscenes/m3ops.py` (`vent_shaft` corrugated steel crawl, `vent_exit` kitchen peek fixing old `BLEND_RGBA_ADD` white slab, `m3_volkov_gives_mags` lit alcove + detailed 9mm mags), `cutscenes/k9.py` (receiver glint + task light + stat plate), `cutscenes/chair.py` (richer concrete wall/lighting preserving `t=70` palette contract), `cutscenes/m3broadcast.py` (`m3_bcast_fail_retry` re-arm bar), `missions/m3/draw.py` (Vostral pedestal dust/cone), `missions/m0/__init__.py` (`_draw_inspect` wooden military crate + Guard seal + manifest clipboard).
- **Verified**: visual contact sheets eyeballed across all 54 scenes + `ACARISTAN_CUTSCENE3D=0` fallback check (0 errors), `docs/ARCHITECTURE_MAP.md` & `docs/FILE_INDEX.md` synced (`sync_arch_map --check` OK), `ae_normalize --changed` OK, `compileall -q src` OK, `check_boundaries.py` OK (0 engine violations, W1 89 = baseline), `test_m7_campaign` 30/30 OK, `smoke_test.py --fast` **SMOKE TEST: OK**.

**PREVIOUS (2026-11-25):** Removed em dashes outright (no dash substitution) from the 6 user-facing strings in `src/launcher/updater.py`, `src/launcher/window.py` and `src/missions/m8/revenge/chase3d.py` (patch headline, window caption, patch-mode badges, MISSILE LOCKING HUD). Em dashes in code comments/docstrings and docs were left untouched per the user's scope choice. Verified 0 em dashes in game-facing string literals via a tokenize audit; `compileall -q src` OK, `smoke --fast` **SMOKE TEST: OK**. No contract/file/call-chain change, so `ARCHITECTURE_MAP.md` needs no update.

**NOTE (2026-11-25):** Added `vo_batch.py ingest SPEAKER DROP_FOLDER` (1365 lines, map/FILE_INDEX updated) - sorts unrenamed `Generated Audio ...wav` drops by `voice._file_order_key` and maps them oldest-first to that speaker's missing IDs (`--start`, `--align`, `--dry-run`, `--keep`, `--format`, `--no-sync`), writes trimmed takes, moves consumed files to `_done/<VO_ID>__<name>`, auto-syncs manifest unless disabled. Verified with 3 synthetic timestamp-named NARRATOR WAVs: dry-run mapped VO_456/457/458 in order; real run installed 3 takes and moved all 3 into `_done/`; test takes and drop folder deleted, manifest unchanged with `--no-sync`. Gates: compileall, normalize, `sync_arch_map --check`, final `smoke --fast` **SMOKE TEST: OK**. No real AI Studio drops ingested yet.

**NOTE (2026-11-25):** Exported `build/missing_lines.txt` + `build/missing_lines.csv` (303 missing lines, 35 speaker groups, exact `VO_xxx.wav` names) from `VOICE_LINES` with the owner's PowerShell snippet. No source/contract change, so `ARCHITECTURE_MAP.md` needs no update. `sync-manifest --dry-run` reports `KNOWN_MISSING_AUDIO` in sync; no recorded IDs pending removal.

**LATEST (2026-11-25): Colab Qwen3-TTS 1.7B VO pipeline (`tools/vo_batch.py` + new `tools/vo_colab_qwen3.ipynb`, map/FILE_INDEX)** - Reconciled the colab patch on top of existing `make-refs`/`--redo-bodi`: added `colab-pack` (builds `build/vo_colab_kit.zip` with `jobs.json` + 8 `clone_existing` refs built from clean takes + exact transcripts, 14 `design` roles from `DESIGN_ANCHORS`, `BAKED_SCREAMS` excluded) and `colab-import` (trims `VO_xxx.wav` from `vo_generated.zip`, writes `.ogg`/`.wav`, auto-syncs manifest unless `--no-sync`). Notebook has 5 cells (GPU check, upload, VoiceDesign anchors, resumable clone generation, download). Ran all Step 1 commands: compileall OK, `json.tool` OK, `ae_normalize --changed --apply` fixed the notebook to LF, `voice_audit --check` OK, `colab-pack` produced 303 jobs / 1.77 MB. Synthetic `colab-import` check: 1 take installed, 1 recorded ID skipped, unknown ID ignored, test take deleted, no manifest write with `--no-sync`. Gates: `sync_arch_map --check` OK, `compileall -q src` OK, final `smoke --fast` **SMOKE TEST: OK**. Not run: real Colab generation and post-import cache/audit (no generated WAVs yet).

**PREVIOUS (2026-11-25): Blank-speaker Narrator VO + 27 late-registered lines (`app.py`, `voice_manifest.py`, `vo_batch.py`, map/FILE_INDEX)** - `_CutsceneState.update` now fires VO for blank-speaker shots when `voice.find_line("NARRATOR", text)` resolves (title cards still silent); `VO_456..482` registered (14 Narrator + 13 M0/M4/M7/M8 character lines) in `VOICE_LINES` + `KNOWN_MISSING_AUDIO`, never `VOICE_ORDER`. `vo_batch.py` gains `00_NARRATOR`, `make-refs` (10 refs in `build/vo_batches/refs/`), `pack --redo-bodi` (5 old takes re-batched) and a pygame.mixer decode fallback for no-ffmpeg machines. All 27 lines resolve via `find_line`; `pack --redo-bodi` made 39 scripts / 308 lines (2 Narrator batches at top). Gates: compileall, normalize, `voice_audit --check` OK, `sync_arch_map` regenerated + `--check` OK, final `smoke --fast` **SMOKE TEST: OK**. Status: 481 lines / 178 recorded / 303 missing / KNOWN_MISSING 302 (VO_014 still unlisted, pre-existing).

**PREVIOUS (2026-11-25): AI Studio VO batch tooling (`tools/vo_batch.py` new, map/FILE_INDEX)** - zero-CUDA pack/split/sync workflow for the 276 unrecorded lines: `pack` wrote 36 priority-ordered scripts to `build/vo_batches/scripts/` (no numbered prefixes in the paste section); `split` uses silence islands + duration DP -> `assets/voice/<Speaker>/VO_xxx.ogg|.wav` with fades/RMS normalize; `sync-manifest` edits only `KNOWN_MISSING_AUDIO`. Verified with a synthetic 6-burst WAV (6 islands -> 6 exact spans, WAV+OGG writes OK), `status` (454 lines / 178 recorded / 276 missing / 21 groups), `voice_audit --check` OK, `smoke --only voice` OK, `smoke --fast` **SMOKE TEST: OK**, compileall/normalize/`sync_arch_map --check` OK. Pre-existing manifest mismatch left untouched: `VO_007` has a file but is still in `KNOWN_MISSING_AUDIO`; `VO_014` is missing but not listed.

**PREVIOUS (2026-11-25): M8 Revenge kill-cut framing & input lock (`kill_cine.py` + `kill3d.py`, map/FILE_INDEX)** - follow-up to the hijack pass from the 8-frame sheet: MOUSEMOTION/reticle now gated on `can_fire()` (no swivel during Vasile's Maru speech), `AIM_YAW` 16->12, `AIM_PITCH` 24->20, root swivel damped to `0.35 * yaw_off`; `grate` tracks Vasile's live head joint, `walkup` moved south of the catwalk above the handrail for an unobstructed pump-rack two-shot, `finisher` backed off 14 cm, `bodi` pulled back low-wide with connected tracer/flash, `impact` slow-mo flash window extended. Gates: compileall OK, normalize OK, `smoke --only m8` OK, `sync_arch_map --check` OK (FILE_INDEX kill3d 1041 / kill_cine 469). Re-shoot `_shots/kill3d_cine_check.png` 8/8 - all previously cropped/blocked angles now read clean. Probe keeps the `K.abort()` fix (module-level function, not a scene method). Final `smoke --fast` **SMOKE TEST: OK**.

**PREVIOUS (2026-11-25): M8 Revenge kill hijack cinematography (`kill_cine.py` new + `kill3d.py`, map/FILE_INDEX)** - new `missions/m8/revenge/kill_cine.py` owns branch schedules (chest/nutshot/headshot/bodi), collapse tracks with limb lag, Biribel's Fallow 12 pump-rack walk-up, Vasile head-joint-locked finisher, Bodi upward OS-12 and drift; all branches end on `"witness"` to satisfy `check_mission8_vertical_slice`. `kill3d.py` delegates performance/camera/faces, adds `_lights`, `_play_single`, `_trigger_finisher`, `_draw_bodi`; lifecycle/flow unchanged. Gates: `compileall -q src` OK, normalize OK, `smoke --only m8` OK (witness contract green), `sync_arch_map --check` OK (FILE_INDEX kill3d 1042 + new kill_cine 464 row). Probe `_shots/kill3d_cine_check.png` rendered 8 frames across branches; owner-supplied probe one-liner had `ks.abort()` (module-level function), fixed to `K.abort()` in the probe only. Pixel read: impact/witness/Bodi shots clean; `grate` still crops Vasile's head and `walkup` is dominated by Biribel's blue back - sheet sent for owner angle tuning. Final `smoke --fast` **SMOKE TEST: OK**.

**PREVIOUS (2026-11-25): THE CALL trailer placement/combat correctness pass (`tools/trailer_call/scenes.py`, map)** - owner-supplied 5 fixes: `_open_s3_pos` snaps checkpoint guards to clear 3x3 `.` tiles away from booths/barriers/CARS/SANDBAGS/TANKER; `convoy_boom` truck moved to `(-32, 0, 10.5)` clear of `CARS[1]`; `ember_barn` guard 2 moved off the well; `city_hover` drops the camera-tethered yellow laser for fixed flak + short ballistic tracers and AA fire; `rocket_streak` now uses a quadratic Bezier SAM intercept to a 1.62 s flare-decoyed air burst with fireball/flak/blast-light/camera jolt and retimed SFX events; `flash_08` replaced by a Broadcast Plaza night strike with AA explosion and banking gunship. Gates: `compileall -q tools/trailer_call` OK, normalize OK, `render.py --at` OK on all 6 corrected timestamps (eyeballed: no laser, truck clear of car, mid-air SAM fireball, plaza strike), `--sheet` OK 31/31, `sync_arch_map --check` OK. Final renders completed and ffprobe-verified: `the_call_trailer.mp4` 1920x1080/30fps/H.264+AAC/90.000 s (276 MB), `short/the_call_short.mp4` 1080x1920/30fps/H.264+AAC/43.165 s (64 MB); thumbnails regenerated.

**PREVIOUS (2026-11-24): THE CALL trailer visual/audio polish + in-game wreck fix** - owner patch: `src/engine/render3d/vehicle_destruction.py::_build_wreck_core_mesh` now uses charred steel/soot + small ember fissures instead of the giant emissive amber slab (no public API change, benefits in-game wrecks); `tools/trailer_call/scenes.py` adds `_s3_frame`, `_toll_sign_mesh`, `_flat_dead_pose` and fixes soldier overlap, vertical boots, vehicle clipping, stratus line, yellow debug plate, smoke, night villa, jeep impact reaction, cover guards, single-IK close-up, door breach, front-3/4 flash and non-repeated climax; `render.py` expo 0.92 -> 0.80 for estate_gate; `score.py` removes the ricochet chirp, adds 4/4/3 weapon-impact takes, distance-varied footsteps, quieter consonant siren, warmer fire and climax headroom. Gates: `compileall -q src/engine/render3d tools/trailer_call` OK, normalize OK, `check_boundaries` still documented E4 x2 / W1 89 baseline, `ae_api_snapshot check` OK (+0 -0), `smoke --only m8` OK, `render.py --at` OK on all 15 corrected timestamps (eyeballed: dark villa, charred wreck, ROUTE 12 - VAMA sign, smoking jeep), `--sheet` OK 31/31, `sync_arch_map --check` OK (FILE_INDEX vehicle_destruction 1383). Final renders completed and ffprobe-verified with the cleaned audio: `the_call_trailer.mp4` 1920x1080/30fps/H.264+AAC/90.000 s (276 MB), `short/the_call_short.mp4` 1080x1920/30fps/H.264+AAC/43.165 s (64 MB); thumbnails regenerated.

**PREVIOUS (2026-11-24): THE CALL trailer v2 tooling overhaul (`tools/trailer_call/`, map)** - owner-supplied full rebuild of the 90 s cinematic + gameplay trailer, all changes confined to tooling: new `hud.py` (native 1920x804 tactical HUD + AA PSO-1 optics), `scenes.py` (3D/lighting/animation bug fixes, 4 real gameplay sequences, 8 new flash shots + climax surge, dual-pass scope), `render.py` (TPDF dither + shadow-toe grade, multiplicative fades, native HUD/scope shots, clean CTA title), `score.py` (sidechain ducking + diegetic foley), `vertical.py` (43.2 s / 18 bars, new scene names + CTA). Gates: `compileall -q tools/trailer_call` OK, `ae_normalize --changed` OK, `render.py --sheet` OK (31/31 stills, `_sheet.jpg` eyeballed), `render.py --at` OK on all 13 critical timestamps (incl. 80.35 warm-bloom cut), `score.py` built `score.wav`, `vertical.py --thumbs` OK, `sync_arch_map --check` OK. Both video outputs completed and ffprobe-verified: `the_call_trailer.mp4` 1920x1080/30fps/H.264+AAC/90.000 s (277 MB), `short/the_call_short.mp4` 1080x1920/30fps/H.264+AAC/43.165 s (64 MB). No `src/` files touched; three in-game bug sites documented in map only.

**PREVIOUS (2026-11-24): M8 Duty epilogue Maru crutches tail restored (`m8duty_crowd`, map/FILE_INDEX)** - root cause: `draw_maru_with_crutches` was truncated after `cuff_m = _basis_from_xy(right_v, fa)`, so the forearm strut, U-cuff boxes and final `r.add_dynamic(...)` never ran (queued-delta 0). Restored the 15 missing lines (`cuff_mount`, `_add_strut`, 3 cuff boxes + mount block, dynamic submit). Gates in order: normalize OK, compileall OK, `CRUTCHES QUEUED OK, delta= 1`, `m8_duty_film_shots --only epilogue` OK (all sheets, eyeballed), `smoke --only m8` OK, `sync_arch_map --check` OK after regenerating FILE_INDEX (added the m8duty_crowd 550 row; also refreshed pre-existing stale m8dutyfilms 1369 / m8_audio 1221 / ridge3d 1800 counts); final `smoke --fast` **SMOKE TEST: OK**. Map bullet added. Live preview `--dev-mission8-duty-epilogue` owner's call.

**PREVIOUS (2026-11-23): M8 Duty Northern Ridge Gorge + live 1x peripheral scope overhaul (`m8duty_sets`, `ridge3d`, map/FILE_INDEX)** - applied the owner's modular patch:
- `cutscenes/m8duty_sets.py`: new `_clamp`/`_ridge_height`/`_ridge_terrain_mesh`; `ridge_forest` becomes a triangulated Carpathian gorge (flat `r<=18 m` clearing, sniper spur at `eye[1]-0.85` m, +18..+68 m walls, highway at `fwd~154 m`, power pylons, flank crash scar, grounded perch, 2 horizon rings at `r=215/268 m`), angular sight-cone clearance, Last Flight Zone 4 fog/light (`(12,17,30)` 75..360, ambient 0.26 / diffuse 0.56), `ridge_frame(..., roll=0.0)`.
- `missions/m8/duty/ridge3d.py`: `ZOOMS=(18,8,3.8)`, `PERIPH_FOV=54`, starts at zoom 0 aimed at Ucilev; `_populate_world` + `_draw_ridge_snow` feed a 54 deg 1x peripheral pass (quarter-res smoothscale defocus, `_get_periph_tint`, GL-live/software-throttled) under a crisp lens, plus the scope pass with `_housing`/`_lens_alpha`/`_blit_circular_lens`; `_perch_gun_mesh`, truck headlights, Maru crash fire/haze, 4 extra pad lights; `reduced_motion`/`flash_reduction` respected; scope radius `0.42*HEIGHT`, HUD divisor 72.
- **Two fixes to supplied code:** `_PAD_LIGHTS` generator `+` tuple needed `tuple(...)` (import-time TypeError); haze loop unpacked `_off()`'s 3-tuple into 2 (ValueError on first draw).
- Gates: normalize OK, compileall OK, smoke `--only m8` OK, `ae_ci --quick` only documented pre-existing reds, `sync_arch_map --check` OK after FILE_INDEX 599->752 / 1289->1528; 4-frame contact sheet `_shots/ridge_overhaul.png` rendered and eyeballed, headless `--dev-mission8-ridge` boot 8 s with no traceback. Interactive live playtest owner's call (correct flag is `--dev-mission8-ridge`; the supplied `-ridge` suffix is ignored).
- **v2 visual-correctness pass applied same day** (owner patch from the sheet): smooth V-shaped gorge + 12 m heightfield, curved road/pylons/cables, octagonal apron and flat scorch (no curb boxes), visible grounded perch and 132 wall spruces, moiré-free fog/light 52..250 / 0.17/0.42 with `_pad_pools()`, VIP wreck at `_off(9.4,-3.6)` yaw 225 with smoke + headlight haze, dark coated intro lens, numpy peripheral tint/lens alpha, 2-stage blur and a PSO-1 reticle; cheek-weld triangle removed. Re-rendered `_shots/ridge_overhaul_v2.png` (all 4 frames OK); gates re-run: normalize, compileall, smoke `--only m8`, `sync_arch_map --check` OK (FILE_INDEX 806 / 1600). Pixel read sent to owner: intro still shows a large flat grey perch shelf at the bottom edge and the periphery reads very dark; otherwise the listed flaws are visibly fixed. Earlier `tuple(...)` / 3-tuple-unpack fixes were preserved in the owner's re-sent snippets.
- **v3 framing cleanup applied same day**: organic jagged granite notch replaces the flat shelf/log (crags + spruce boughs at `+-20..26 deg`, outside the scope tube), uniform snow albedo (checkerboard gone), A-frame lattice pylons, front tripod to `(-7.8,-2.0)`, x4 yaw `-1.8 -> +0.6` so the burning chopper is fully framed, shorter/dimmer snow, raised intro rifle, brighter peripheral tint (`k 0.78..0.42`). Re-rendered `_shots/ridge_overhaul_v3.png`: all 4 frames OK, no flat slab or checkerboard, chopper fully in frame, periphery readable. Gates: normalize OK, compileall OK, smoke `--only m8` OK, `sync_arch_map --check` OK (FILE_INDEX m8duty_sets 823 / ridge3d 1600); final `smoke --fast` **SMOKE TEST: OK**. Only minor pixel note: the intro rifle's coated objective still reads as a pale blue octagon at the bottom of panel 1.
- **v4 sniper-hold / hitbox / ballistics fix applied same day** (`ridge3d.py`): `_recolor_sniper_face` (dark coated lens + walnut stock) shared by intro and world meshes; `hold_frame(..., "sniper_rifle", "ready")` on Ucilev's `life_pose` with the baked rifle submitted at the solved `(origin, basis)` and `rifle_on=False`; dropped rifle spawns from `_u_gun_xform`. Full 4-sphere hit stacks (head/chest/pelvis/legs) for Ucilev, Retardovici and Guards; quadratic `u^2` drop/drift on the bore ray, no `k_pull` teleport or duplicate impact kick, true near-boot vs past-body misses, small depth-sorted snow kickup. Re-rendered `_shots/ridge_overhaul_v4.png`: all 4 panels OK (two-handed hold, clean snow miss, tracer to chest, chest hit + dropped rifle). Gates: normalize OK, compileall OK, smoke `--only m8` OK, `sync_arch_map --check` OK (FILE_INDEX ridge3d 1647); final `smoke --fast` **SMOKE TEST: OK**.

**PREVIOUS (2026-11-23): Shared 3D Vehicle Explosion Overhaul (`blast_sprites`, `vehicle_destruction`, `trap3d`, `engine_api.json` + map)** - replaced the campfire-lobe fireball and debug shockwave ring in `engine.render3d.vehicle_destruction` with a procedural billowing blast pipeline:
- **Procedural cached blast sprites (`src/engine/render3d/blast_sprites.py`)**: pure engine (`stdlib`/`pygame`/`numpy`), 3 variants x 12 cooling phases (`fireball_sprite`) transitioning from white-yellow core through orange/crimson to top-lit dark smoke + additive glow, plus `flash_sprite`, `ground_flash_sprite`, and `prewarm()` (~100 ms cold, 28 fireball callbacks ~0.20 ms warm). All blast sprites use `phys_occ=True` with radius-scaled `occ_bias` (`rad_m * 0.8` / `rad_m` / `max(0.8, rad_m * 0.9)`) to eliminate the GL flat-bottom ground cut.
- **Destruction sequence (`vehicle_destruction.py`, `trap3d.py`)**: removed `add_line3d` shockwave ring; precomputed fireball lobes in `VehicleDestruction.__init__`; added tan dust skirt + delayed dark smoke column (`max_puffs=96`); ramped `fire_mounts` in after `fireball_dur * 0.45`; toned down hot debris (`ember=(128,48,22)` mix 0.28); added fireball puffs on cook-offs; removed duplicate `blasts`/`_spawn_blast_puffs` in `trap3d.on_truck_crash`.
- **Gates**: `compileall -q src` OK, `test_vehicle_destruction` 6/6 OK, `test_m8_duty_mansion`+`test_m8_chase_gun`+`test_m8_chase_traffic`+`test_m8_ucilev_boss` 48/48 OK, `ae_api_snapshot check` OK (94 modules, 700 public names), `smoke_test.py --fast` **SMOKE TEST: OK**, `ae_normalize --changed` OK. Pre-existing unrelated reds unchanged (`check_boundaries` E4 x2 + W1 89, `ae_ci --quick` `oil_rig_3d` global name, D4/D6, stale bake 20, `test_m6_insert_ground`, `test_m8_chase_scenery`, `test_m8_trap_mechanics` 2 pre-existing failures). Visual contact sheets verified in `scratch/veh_*.png`; live eyeball in M8 (`--dev-mission8-*`) owner's call.

**PREVIOUS (2026-11-22): M8 Duty Ucilev Boss Overhaul (`flight3d`, `flight_fx`, `flight_set`, `m8_audio`, `flow`, `m8dutyfilms`, `test_m8_ucilev_boss` + map)** - rebuilt M8 Duty's Last Flight Section 4 Ucilev duel and `crash_spin` handoff into a 3-phase boss fight:
- **3-Phase Destructible Subsystems (`flight3d`, `flight_fx`)**: replaced the `780/420/180` HP pool and `UCILEV_FLOOR_HP` stall with `UCILEV_SUB_HP` (`spotlight` 1100 -> `pod_l`/`pod_r` 950 each -> `turbine` 550) anchored in `CS._xf`-matched local space (`cs_matrix` using `rot_z(+roll)`), weakpoint sphere priority + `1.25x` crit / `0.35x` hull spill, `1.35 s` stagger protection + micro `_hitstop`, Maru evasive banking (`_evade_roll`, `_evade_y`), live spotlight sweep beam, burning wing pods & exposed dorsal turbine core (`draw_ucilev_fx`), HUD lock brackets, and 3-segment boss phase bar.
- **Ace Flight & Northern Ridge Gorge (`flight3d`, `flight_set`)**: extended Zone 4 corridor bake to `z=5800` with a widened alpine basin orbit (`z=5280..5550`, `UCILEV_V=28.0`, `UCILEV_ORBIT_R=46.0`) and C1-continuous `_gorge_pose` past `z=5400` (zero corridor stall); added 4 gorge landmarks (`z=3460` Retardovici crash clearing, `z=3820` 34 m Iron Gorge trestle bridge, `z=4280` relay bunker + searchlight, `z=4780` gorge power pylons), `draw_gorge_snow`, ace maneuver state machine (`dive`/`stalk`/`spotlight_sweep`/`sam_hover` -> `strafe_arc`/`pod_salvo`/`canyon_pass` -> `close_duel`/`cliff_feint`/`ram_pass` -> `1.45 s` `climax` fakeout -> `_ucilev_kill_shot` with `bypass_dz=True`).
- **Subsystem Checkpoints (`flight3d`, `core/state.py`, `flow`)**: destroying `spotlight`, `pod_l`, or `pod_r` saves a `STATE.m8_ucilev_cp` snapshot (phase, remaining subsystem HP, `sec_t`, label), grants `+15/+20` hull + `+1` flare, displays a `CHECKPOINT - ...` banner in `_hud()`, protects `climax` against fatal damage, and respawns Maru cleanly in starboard view with full hull/flares (unit test `tests/unit/test_m8_ucilev_boss.py` 6/6).
- **Audio & Crash Handoff (`m8_audio`, `flow`, `m8dutyfilms`)**: added `m8_rotor_pass`/`m8_subsys_boom` (`rotor_pass`, `subsys_boom`) and `"flight_boss"` score when `cp >= 4`; `crash_spin` renders damaged Phase-3 Ucilev peeling across `(18,26,34)->(-2,33,56)` via `FX.draw_ucilev_fx`. Added `tests/unit/test_m8_ucilev_boss.py` (6 unit tests).

**PREVIOUS (2026-11-21): M8 Duty Overhaul — 4-Phase Master Plan (`chase_set`, `flight_fx`, `flight3d`, `flight_set`, `mansion_env`, `ridge3d`, `m8dutyfilms`, `flow`, `app`, 4 Duty timelines + map/FILE_INDEX)** - executed all four phases of the M8 Duty Master Plan:
- **Phase 1 (Grounded Starboard Door-Gunner Rig & Flight Choreography)**: replaced wall-slicing `chase_set.maru_gunship_fpv_parts()` with an intact starboard-door FPV variant (uncut cabin roof, overhead ribs, port wall, rear bulkhead, and A/B pillars; drops only center-aisle pintle nodes, `sliding_door_*_stbd`, and starboard weapon pod/pylon; `put_maru_gunship(..., fpv=True)` disables hard solid `main_rotor` mesh while the intact roof/lintel hides the mast). In `flight_fx.py`: anchored rigid sill pintle at `PINTLE_PIVOT_LOCAL=(0.94,1.22,0.30)` with `TRUNNION_LOCAL=(0,-0.055,0.180)`, wired `_maru_interior_accents(info)`, `_pintle_yoke_mesh()`, and 7-segment catenary `_draw_ammo_belt()`, and reversed gun/camera hierarchy (`gun_at = pivot_w - basis*TRUNNION_LOCAL`, `gunner_eye` behind stock aligning to `(0,SIGHT_Y,OPTIC_Z)` on RMB ADS). In `flight3d.py`: clamped starboard firing arc `REL_YAW_LIM=(8.0,152.0)` / `PITCH_LIM=(-62.0,20.0)` with soft stop damping and compass stop ticks, continuous clockwise `cp=0` pylon orbit (`START_A_DEG=104.0`, `LAWN_R=38.5`), west-flank port-crabbed corridor flight (`corridor_x-10.0`, `corridor_yaw-33.0`), and Ucilev `+20..+108 deg` starboard passes.
- **Phase 2 (360° Horizon Sealing & Full-Corridor Environmental Rebuild)**: extended `mansion_env._plain` to `+-380 m` and added 360° outer forest + capital skyline glow ring (`r=186..216 m`). In `flight_set.py`: set `FOG_START=100.0`, `FOG_END=375.0`, widened terrain ribbons to `x=+-460 m`, added camera-anchored 360° horizon silhouette rings (`_urban_horizon_ring` + `_mountain_horizon_ring` via `draw_horizon_ring(r, hpos)`), and rebuilt Zones 1–4 (deep `+-260 m` cross-streets, stranded trams, stalled convoys, zero-gap Broadcast Plaza with bunkers/guy-wired 88 m tower/microwave dishes, gradual industrial & rail-yard transition `z=1980..2240`, Route 12 Carpathian foothills + parallel railway + 4 landmarks at `z=2420,2680,2920,3160`, and steep `+45..95 m` Northern Ridge Gorge with 6 spruce bands, snow-dusted crags, and valley mist).
- **Phase 3 (Physical 2-Stage Rockets & Flight Combat Feel)**: replaced discriminant speed-warp `_rocket_intercept` and `hp.z-2` pop-out deletion with real 2-stage missile kinematics (`phase="boost"|"cruise"|"ballistic"|"decoyed"`, `kind="rpg"|"sam"`, `ROCKET_BOOST_V=18.0`, `ROCKET_RPG_V=52.0`, `ROCKET_SAM_V=60.0`, `SAM_TURN_DEG_S=62.0`, `ROCKET_TELE_S=1.0`, `_rocket_lead_point` + `_rotate_dir_bounded`), launch backblast flash + rising white exhaust column (`draw_launch_backblasts`), `0.6 m`-sampled 32-segment contrails, `1.35..1.50 m` range-scaled shootdown sphere, `1.2 s` physical doorway flyby misses, and HUD acquisition diamond (`<130 m` full readout, faint acquisition on launch).
- **Phase 4 (Seamless, Non-Fade Transitions Across All of M8 Duty)**: added `"hard_cut_in": true` support in `app.py` (`_m8_film_pending`) and `m8.d_{liftoff,crash,epilogue}.timeline.json`; added full-frame retracting-letterbox match-cuts (`_finish_full`) in `m8dutyfilms.py` for `approach_gate -> mansion3d cp=0` and `liftoff_maru -> flight3d cp=0`; replaced `flight3d` `cp=0 -> cp=1` navy veil and `_setup(1)` reset with a live 3D low-cloud bank traversal (`_advance_section(1)`), added Ucilev's canyon dive-in entrance at `cp=3 -> cp=4`, and hard-cut from the spinning cabin into `crash_spin -> crash_black` tree-impact smash-cut; added live `1.3 s` rifle-shouldering iris-scope entry and `1.8 s` cold wind silence hold in `ridge3d.py` snapping into `d_epilogue`'s CRT power-on scanline flash (`_crt_power_on`).

**PREVIOUS (2026-11-21): Shared Engine 3D Vehicle Destruction System (`engine.render3d` + `game.vehicle_fx` + 4 M8 scenes + unit tests)** - built one shared pure-engine vehicle destruction system (`src/engine/render3d/vehicle_destruction.py`, re-exported from `engine.render3d`) with authored profiles (`VEHICLE_PROFILES` + `get_vehicle_profile`) for `car`, `jeep`, `truck`, `gun_truck`, `aa_truck`, `tanker`, `gunship`, `gunship_air`, and `tractor`. Each profile spawns recognizable 3D flying vehicle parts (`PartBody` with velocity inheritance, gravity, floor bounce & settle), stationary hull hop-and-sag (`hull_transform`), charred/ember interior cores, ground scorch decals, shockwave rings, anchored fires, and delayed secondary cook-offs. Added thin `src/game/vehicle_fx.py` (`default_vehicle_fx`) bridging `cutscenes.fire3d` and caller-supplied `m6fx3d` without adding W1 boundary edges. Wired into `m8/duty/flight3d.py` (+ `flight_fx.py`), `m8/revenge/chase3d.py`, `m8/revenge/trap3d.py` (with charred crashed truck mesh), and `m8/duty/mansion3d.py` (+ `mansion_set.py` dynamic hull hop/sag). Added `tests/unit/test_vehicle_destruction.py`, updated `tests/api/engine_api.json` (93 modules, 696 public names), and updated `docs/ARCHITECTURE_MAP.md` §§2–3. Gates: `ae_normalize --changed` OK, `compileall -q src` OK, `ae_api_snapshot check` OK, `check_boundaries` zero new issues (E4 x2 + W1 89 unchanged), `test_vehicle_destruction` + `test_m8_duty_mansion` + `test_m8_chase_gun` + `test_m8_chase_traffic` 42/42 OK, live 4-scene destruction probes OK, `smoke_test.py --fast` **SMOKE TEST: OK**. Interactive visual playtest owner's call.
**PREVIOUS (2026-11-21): M8 Duty rocket-difficulty + night-canyon readability pass (3 files + map/state)** - owner supplied three diffs; applied all hunks plus one fix: the new `_add_building` storefront sign used `seed_h` before its definition, so the seed is now computed at function top and the later duplicate removed. Rockets: hit sphere 2.8->0.90 m, no free -0.14 heat cooling, speeds 22/28/26 + DMG 18, ground cap 180 m (air 220, rpg/aa 185), HUD lock diamond only inside 105 m, smaller flare/seeker glow. Sightlines: altitude 21.0/19.5 m, gp -6.5, fog 0.0028 with FS.FOG, brighter albedos/light; corridor FOG (12,17,30) 130..560, aim-forward lamp focus (26 lights / 28 pools), cross-streets to +-180 m + flanking blocks, tier-4 skyline, more barricades and Route 12 ridges. Gates: compileall, ae_normalize, smoke `--only m8` OK; probe 108991 faces / 187 lamps / cp0/1/2/4 render clean; `--dev-mission8-duty-flight-road` boot 6 s headless with no traceback. Map §7 + FILE_INDEX 623->664 + cerebrum + buglog updated. Visual playtest owner's call.
**PREVIOUS (2026-11-21): M8 Duty road-rocket lead-intercept fix (1 file + map/state)** - owner root cause: pure pursuit at 14/8 m/s against the 34 m/s heli has no intercept solution from roof/flank/gunship launchers, and aa/gunship telegraphs re-rolled `rng.random()` after the 0.85 s windup or aborted on the dz re-check. Applied the full patch to `flight3d.py`: `ROCKET_ROAD_V`/`AIR_V` 14/8 -> 22; new `_heli_vel()` (finite-difference `_heli_pos`, backward at section end) + `_rocket_intercept()` (solves `|(tgt-p)+vh*t|=s*t`, speed floor `1.12*s_min+1`), used by `_fire_rocket`, `_rockets_update` (9.0*dt turn) and `_ucilev_kill_shot`; `e["rk_tele"]` separate from bullet `tele`, with relaxed dz gates 75/36 m mid-windup and ground 105 m. Verified: compileall OK, normalize OK, smoke `--only m8` OK (0 checks), numeric probe cp1 roof/ground RPG + cp1 gunship + cp4 ridge all close to 2.8 m in 2.4-5.8 s at vh_z=34, both live jumps boot 6 s headless with no traceback. Map §7 rocket bullet + FILE_INDEX 1814->1872 + cerebrum + buglog updated. Visual playtest still owner's call.
**PREVIOUS (2026-11-21): M8 Duty real-GLB FPV clip + world-space rocket physics (4 files + map)** - owner supplied two root-cause fixes with full diffs; applied 24 exact context-matched edits. (1) `chase_set.maru_gunship_fpv_parts()` builds a cached sightline-clipped FPV fuselage from `maru_gunship.glb` (drops pillars/mullions/eye-level pods, plane-clips rear walls/doors at y<=1.04, emissive avionics); `put_maru_gunship(..., fpv=True)` keeps the full hull for films, and `flight_fx.draw_cabin_and_gun` / `gunner_eye` (floor_y+1.06) / `m8dutyfilms.liftoff_maru` use the clipped path with GLB anchors and `-hroll`. (2) `flight3d` rockets fly their velocity vector in world space (no hvel/loft), with new road/air/estate speeds, front-cone launch gates, farther gunship/Ucilev stands, 250 m rpg/aa range and flares inheriting 0.78*HELI_V. Verified: compileall OK, `ae_normalize --changed` OK, smoke `--only m8` OK (matches 0 checks), headless probe (3008->2188 faces / 72 emissive, put OK, cp=0/1/4 90 frames, 3 whip frames) OK. Map §4.3/§7/§8.1 + stale cerebrum FPV note corrected. Live interactive eyeball (cp=0/1/4 + liftoff) still owner's call.
**PREVIOUS (2026-11-21): M8 Duty flight sightline / rocket-readability pass (4 files + map)** - owner supplied three root causes + full diffs; applied 41 exact context-matched edits (CRLF/LF-safe, all files LF). (1) `flight_fx.draw_cabin_and_gun` now submits `fpv_gunship_mesh()` + `rotor_mesh()` instead of the heavy closed `maru_gunship.glb`; new local anchors `FPV_PINTLE_TOP/PILOT_SEAT/ROTOR_HUB`, `gunner_eye` at y=1.56, roof y=2.34, pods moved aft z=-0.58, tail beacon dropped. `m8dutyfilms.liftoff_maru` uses the same anchors from `whip_u>=0.85` + `fpv_rotor_cut`, so the match cut no longer pops cabin/actor (resolves the known issue in the entry below). (2) `flight_set` Tier-1 set back to 22.5+w/2 with 13 m sidewalks / 14..22.5 m heights, tiers 2-3 pushed to 52/54 and 98, rooftop spawns 13..25 m, pines `(18,34,56)`; `flight3d` weaves `corridor_x(z)+5.5*sin(rt*0.36)` at 29 m for cp 1-2, aim straight down the boulevard. (3) `_can_launch_rocket()` gates front-hemisphere launches only and drops lock once a rocket passes `hp.z-4`; closing speed controlled in the heli frame (`ROCKET_V=18`, `ROCKET_CLOSE_ROAD=24`, loft arc, 0.85 s telegraph, 2.8 m shootdown), `"rocket_f"` callout, camera-basis off-screen chevrons, and `draw_rocket` finally renders `rk["trail"]` as a glowing taper + bright head-on flare + denser smoke. Gates in requested order: compileall OK, `ae_normalize --changed` OK (`AE NORMALIZE: OK`), `smoke --only m8` OK, plus `smoke --fast` **SMOKE TEST: OK**. Headless boot probe: both `--dev-mission8-flight --m8-cp=1` and `--dev-mission8-liftoff` stayed alive 7 s with no traceback. Map: new superseding M8 Duty bullet + corrected the stale GLB-anchor note; buglog `bug-m8-duty-flight-sightlines-rockets-20261121`. **Interactive visual eyeball of Curfew Boulevard + liftoff match cut is still the owner's call** (I cannot see the live window).

**PREVIOUS (2026-11-21): M8 Duty Last Flight corridor/encounter overhaul (4 files + map/FILE_INDEX) - owner-supplied unified diffs were NOT present in the working tree (files were at pre-overhaul baseline; hunk line numbers approximate), so reconstructed them as context-matching patches and applied all 4 files: `flight_set.py` 15 hunks, `flight_fx.py` 13, `flight3d.py` 25+19, `m8_audio.py` 3 + one direct fix. One correction needed: the generated `_add_building` hunk left the old `def` line as context (IndentationError); removed it. Gates in requested order: compileall OK, `ae_normalize --changed` OK, `smoke --only m8` OK (matches 0 checks - names contain "mission8"), `ae_ci --quick` only the documented pre-existing reds (E4/W1 89, global names, D4 hard=2, D6, stale bake 20, unit 637) - identical to the pre-patch run, no new reds. Also `smoke --only mission8_duty,engine3d` OK; `sync_arch_map --check` STALE -> regenerated FILE_INDEX line counts (m8duty_sets 341->348, m8dutyfilms 1199->1217 from other WIP; m8_audio 1034->1074, flight3d 1477->1736, flight_fx 727->901, new flight_set 623) + added a hand-written map bullet (outside AUTO markers); recheck OK. Headless probe: cp0..cp4 all boot/warm/update/draw 90 frames with no traceback (targets spawn, flak pops, Ucilev phase2 light-off verified), tanker 16.5 m chain detonation kills an adjacent guard, `shot_pcm("m8_flak")` renders. **Known issue to eyeball:** `m8dutyfilms.liftoff_maru` at `whip_u>=0.85` still submits procedural `FX.fpv_gunship_mesh()` + Maru at old `(-0.46,0.20,1.68)` while flight now uses the GLB + `info["pilot_seat"]` (-0.42,0.62,1.92); camera/aim still match because both call `gunner_eye`, but cabin/actor pop at the cut. Film file not in the owner's 4-file diff, so left untouched and documented in the map. Interactive play-test still owner's call.

**PREVIOUS (2026-11-21): M8 Duty Liftoff cutscene cinematic overhaul (5 files + map/FILE_INDEX)** - `mansion_set.frame(..., roll=0.0)` adds optional camera roll; `m8_audio.FILM["m8d_liftoff_study"]` changed from `("road", "f_night")` to `("flight", "f_heli")` so rotors/score run unbroken into Last Flight. `cutscenes/m8dutyfilms.py` (802->1199): added `_handheld` (respects `SETTINGS.reduced_motion`), `_rotor_wash`, `_air_streaks`, `_heli_nav_lights`, `_gunship_lights`. Shot 1 (`liftoff_study`): physical `locomotion_pose` sprint + smooth blend to upward `hold_weapon(..., aim=pos)` tracking, 3-round OS-12 burst (`2350/2520/2690 ms`) with muzzle flash/tracers/skid ricochet sparks, Bodi emerging from terrace doors, low-angle camera keeping Biribel and full VIP chopper in frame. Shot 2 (`liftoff_window`): dark mahogany/brass/burgundy-leather VIP bench interior + vertical steel grab-rail + cockpit pilot + controlled warm key/moon rim/strobe lighting; Retardovici seated on bench (`max_y 1.98..2.01 < 2.14`) gripping rail via `solve_arm_safe` with animated smug right-arm gestures (`grin`->`angry`) and elevated aerial angle showing receding estate/city lights below. Shot 3 (`liftoff_maru`): flare-in hover with nose spotlight + Bodi/Alex on terrace, Biribel `locomotion_pose` sprint (`z=hz-1.10`) + athletic balustrade vault (`t=2350..3350`), then clean unobstructed whip (`whip_u` settles `4330 ms`) straight into exact `FlightScene` cp=0 `gunner_eye` (`(17.53,9.5,43.95)`, `gyaw 116`, `gpitch -3`, `groll 8`, `fov 62`, `aim 206/-14`) behind `FX.tactical_lmg_mesh` + articulated pintle arm for a seamless `cut_to_play` match cut. `m8.d_liftoff.timeline.json` syncs sprint steps, 3-shot burst + ricochet, vault cloth, landing thud and `rifle_handle`; `tools/m8_duty_film_shots.py` synced to `(4000, 4600, 4600)`. Contact sheet `_shots/m8_duty_films/sheet_liftoff.png` eyeballed (GL + software headless OK). Interactive: `python acaristan.py --dev-mission8-liftoff`.

**PREVIOUS (2026-11-21): M8 Duty Shot 1-3 screenshot fixes (owner patch, 5 files + map/FILE_INDEX)** - Shot 1: `m8dutyfilms._vip_open_body` now Sutherland-Hodgman clips spanning port-wall GLB triangles into 4 clean pieces around `z -0.08..1.42 / y 0.56..2.16` (sealed 1.56x1.70x1.96 cabin box, roof cap 2.20, rail-mounted slid-aft panel with recessed window); Retardovici in a true low crouch (`lhip_p=72/lkn=102/lank=24`, `rhip_p=66/rkn=96/rank=24`, head top ~1.76 m) clears the lintel; `liftoff_window` eye `(-6.6+0.4u,0.72,3.6-0.25u)` -> tgt `(-0.18,1.32,0.55)`, `liftoff_maru` approach `eye_ext (-1.4..2.2,hy+2.45..2.50,hz-4.4..-3.6)`. Shot 2: estate poplars + mulch moved to `x=+-26.5, z=40.5+6k`. Shot 3: `flight3d._heli_tilt` estate roll/pitch 8/-3, `flight_fx.gunner_eye` `ly=fy+0.92/lz=0.40+cos(rr)*0.24`, LMG `fwd_off=0.78-0.06*ads`/`rg_off=0.225-0.120*ads`/`up_off=-0.255+0.030*ads` + toe-in `-5+2*ads`/`4.5-0.5*ads`, ammo-pouch submit deleted (brass box floated through receiver), bore z 0.735; `stucco`/`ashlar` tex3d replaces `m7_plaster`/`m7_stone` across `mansion_set`/`mansion_env`. Gates in order: normalize OK, compileall OK, `m8_duty_film_shots --only=liftoff` OK (sheet eyeballed: clean doorway, head inside with headroom, cabin whip over estate), hip/ads FlightScene renders OK (no floating pouch, reticle clear, no pod/rotor intrusion), `smoke --only m8` OK (zero checks), `--only mission8_duty,engine3d` OK, `smoke --fast` **SMOKE TEST: OK**, `ae_ci --quick` only documented pre-existing reds (E4/W1 89, global names, D4/D6, stale bake, unit). Stale `build/ae_ci/.lock` from a user-interrupted run cleared before re-run. FILE_INDEX m8dutyfilms 730->782 / flight_fx 625->623; map §§M8 Duty bullets + stucco/ashlar note + new Shot 1-3 bullet; buglog `bug-m8-duty-shot123-screenshot-artifacts-20261121`. Temporary `_flight_diag.png` deleted; `_flight_hip.png`/`_flight_ads.png` kept. Interactive eyeball still owner's call (`--dev-mission8-liftoff`, `--dev-mission8-flight`). Follow-up (same day): the "president" rig is 2.276 m standing, so the earlier 1.76 m head estimate was wrong; new cached `_vip_pose()` uses a deep forward squat (`lhip_p=112/lkn=134/lank=0`, `rhip_p=106/rkn=130/rank=0`, spine 38, head_p -22) and a load-time `Humanoid.build` vertex check (`max_y <= 1.94`, tightened until met - resolves 116/138/41/-24: min_y 0.550, max_y 1.913, 22.7 cm under the lintel); feet x -0.52 -> -0.44, `liftoff_window` eye `(-6.2+0.35u,0.78,3.3-0.25u)` -> tgt `(-0.24,1.24,0.58)`. Re-ran normalize, compileall, the pose probe (0.550/1.913) and the Liftoff sheet (figure fully inside doorway, headroom clear); FILE_INDEX m8dutyfilms 782->802 and map §M8 Duty bullets corrected.

**PREVIOUS (2026-11-21): terrace balance / sealed VIP doorway / Route 12 rocket sightlines (owner patch, 3 files)** - using `TERRACE=(-9,36,9,52)` from `mansion_set`: `liftoff_maru` hovers outside the east rail at `(12.4,hy+0.25,hz-0.5)` with `gyaw=205-40u-10climb` and the starboard door at local `(0.98,0.58,0.28)` / yaw 165, so wingtip/skids/rotor clear `x=+9.0` and Biribel leaps across; `_vip_open_body` cuts only `y 0.56..2.02 / z -0.05..1.35`, seals a dark interior cabin box, adds slid-aft door panel + dome light and crouches Retardovici at `(-0.62,0.54,0.66)`; `liftoff_window` is a 3/4 front-port climbing shot. Flight: `gunner_eye` leans onto the doorway threshold `lx=0.96*tanh(3.2*sin(rr))`, `_heli_pos` road x `road_x-8.5+4.5*sin`, `_heli_yaw=road_yaw-28` port crab while `mount_yaw` stays `road_yaw`, air streaks use `flow_yaw=road_yaw`, and rocket plume length/radius + tail/nose glows + smoke puffs enlarged. Gates in order: normalize OK, compileall OK, `m8_duty_film_shots --only=liftoff` + `--only=crash` OK (sheets regenerated; sky leak gone, heli outside rail, cabin whip now looks over the estate), `smoke --only m8` OK, `--only mission8_duty,engine3d` OK, full `smoke --fast` **SMOKE TEST: OK**, `sync_arch_map`/`map_assets3d` --check OK. Map §7 camera/asset bullet corrected; FILE_INDEX m8dutyfilms 718->730 / flight3d 1470->1471 / flight_fx 624->625; buglog `bug-m8-duty-liftoff-flight-sightlines-20261121`. Live: `--dev-mission8-duty-flight --m8-cp=1`.

**PREVIOUS (2026-11-21): Maru gunship GLB into Last Flight + Liftoff/Crash, forest/wreck/handoff/framing pass (owner patch, 5 files)** - `chase_set._load_glb(..., return_paths=True)` records per-face node paths; `maru_gunship_parts()` splits `assets/3D/maru_gunship.glb` by root node into fuselage/boom/main rotor/tail rotor + anchor info (probe 3008/388/320/208 faces; `floor_y=0.574`, `pintle_top=(0,1.26,0)`); `put_maru_gunship(..., tail_on/main_on/burned)` submits it with charred/severed variants. `flight_fx.gunner_eye` uses `floor_y+1.09` with a `+0.16` mullion clearance; `draw_cabin_and_gun` takes `hpitch/hroll` and passes `-hroll` for `CS._xf` polarity; `FlightScene._warm` prewarms the parts. `m8dutyfilms._gunship` uses the same path: `crash_spin` strips only the boom, `_crash_set` keeps the fuselage-only wreck and moves it to `CRASH+(2.6,5.6)`; `m8duty_sets` swaps the khaki pyramids for slimmer 7-tier dark spruces + denser skirt + flat blades; `_crash_actors` retunes Maru's reach/`R_start`/`O_draw`, returns its pose, and `crash_better` tracks Maru's live head joint. Gates in order: normalize OK, compileall OK, `m8_duty_film_shots --only=liftoff` + `--only=crash` OK (both sheets regenerated), `smoke --only m8` OK, `--only mission8_duty,engine3d` OK, full `smoke --fast` **SMOKE TEST: OK**, `sync_arch_map --check` + `map_assets3d --check` OK. Sheets eyeballed: heli split, dark pines, grounded wreck and rifle handoff all read; **two frames still want owner dial-in** - `liftoff_maru_t4370` cabin whip is dominated by the airframe interior, `crash_better_t1560` head close-up reads dark/oddly angled. Interactive: `--dev-mission8-duty-liftoff` / `--dev-mission8-duty-flight`. Map §§3/4.3/7/8.1 + FILE_INDEX line counts updated.

**PREVIOUS (2026-11-20): M8 Duty crash - OS-12 replaced by the baked sniper rifle + grounded handoff** - new `tools/ae_import_sniper.py` bakes `assets/3D/lowpoly_sniper_rifle.glb` -> `content/meshes/sniper_rifle.mesh.json` (1304 raw tris -> 1264 faces / 746 verts, cell 1.5 mm, 1.18 m; meta butt/guard/fore mirrored by new `engine3d.hold.GRIPS["sniper_rifle"]`). `cast3d.RIFLE_ASSETS` + `m6world3d.hum` gain the `sniper_rifle` flag (procedural scoped-rifle fallback). `m8dutyfilms._crash_actors` now uses the sniper in all three crash films: `O_start/R_start` lock to Maru's real rhand while he leans to extend it, Biribel leans in to reach the pistol grip (<= ARM_REACH 0.58 m), and `pull_u` interpolates the world prop to `b_final`'s `pose_world()` (`O_end/R_end`) pinned to Biribel's live rhand/fore via `_interp_rot` + `hold_cached(...,"ready")`, handing off at `handoff_u >= 1.0` with no mid-air lift/snap. Gates in requested order: importer OK (meta matches GRIPS exactly), normalize OK, compileall OK, `ae_hold_check`/`ae_validate`/`ae_timeline_check` OK, `m8_duty_film_shots --only=crash` OK (sheet `_shots/m8_duty_films/sheet_crash.png` eyeballed: rifle starts in Maru's hand, transfers smoothly, locked in Biribel's hands during `crash_promise`), `smoke --only m8` OK, `test_hold` 5/5, full `smoke --fast` **SMOKE TEST: OK**, `sync_arch_map --check` + `map_assets3d --check` OK. Map §§2.1/5/7/8.1/8.2 + FILE_INDEX tools row updated; regenerated auto sections restored one pre-existing `_CONTRAST` note the generator had dropped from inside the AUTO:sigs block. `check_boundaries` still pre-existing E4 x2 + W1 89 (violations in untouched files; my diff adds no shared->mission edges); buglog `bug-m8-crash-floating-rifle-20261120` added. Interactive eyeball: `python acaristan.py --dev-mission8-crash`.

**PREVIOUS (2026-11-20): M8 Duty film camera-framing pass (owner patch, `m8dutyfilms.py` + one line in `m8duty_sets.py`)** - projection audit found most of the 16 Duty cameras mis-framed: `approach_aerial` 73-91 m out in fog, `approach_gate` pushing cast to the left edge, `liftoff_study` Biribel off-screen at t=0, `liftoff_window` 9.1 m back (VIP 25 % frame height), `liftoff_maru`'s cabin whip 1.35 m behind Biribel aiming down, `crash_fire`'s hull projected off-screen right, and eyes/biribel_vo aimed above the eyeline so faces sat below y=0.42. Pulled every camera inside fog_start=36 with subject targets inside x 0.20..0.84 / y 0.14..0.88; `_HULL_CRASH_AT` moved to `(CRASH_AT+1.35, +3.60)` and `crash_forest`'s pine exclusion box follows it. Gates: normalize OK, compileall OK, `smoke --only m8` OK (matches 0 checks), `sync_arch_map --check` OK; headless probe rendered all 16 Duty film scenes at t=0/1000/2600/4600 with no errors, hull/clear-box aligned, forest 4779 faces. Interactive jumps (`--jump m8-duty|m8-liftoff|m8-crash|m8-duty-epilogue`) are owner eyeballs. Full `smoke --fast` running in background at handoff. Map bullet updated (fov 48->50, tgt_y 0.92->0.90, hull/clear-box); no line-count change.

**PREVIOUS (2026-11-20): M8 Duty dev skips for every checkpoint / leg / film (owner patch, 3 files)** - `core/dev_jumps.py` gains 11 targets (`m8-hall`, `-study`, `-helipad`, `-flight`, `-flight-road`, `-flight-tail`, `-flight-ucilev`, `-crash`, `-ridge`, `-duty-epilogue`); `app._apply_dev_args` routes them and lifts `--m8-cp` caps from 2 to 4 for both mansion and flight (mansion `CP_STATE` is 0..4); `tools/dev_panel.py` lists all. Verified: normalize OK, `compileall -q src tools` OK, `--list-jumps` shows all 11, `smoke --only m8` OK, `dev_panel.group_issues() == ([],[],[])`, full `smoke --fast` **SMOKE TEST: OK**. Generator refreshed app.py anchor + FILE_INDEX dev-jump table (`sync_arch_map --check` OK); map §12 prose updated.

**PREVIOUS (2026-11-20): M8 Duty crash screenshot fixes (owner patch, `m8duty_sets.py` + `m8dutyfilms.py`)** - 68 pines in two rings r=5.4..23 m + 16 low shrubs with 5-tier boughs from 0.14*h and dark needle floor (forest 2611 -> 4627 faces); Maru on the mossy log facing 225°, Biribel kneeling SE at 48°; `crash_fire`/`crash_promise`/`crash_better` cameras repositioned for clean head/hull framing, dark `Light(ambient=0.14, diffuse=0.20, sky=0.06)` in `_crash_set`, dimmer fire lights. Verified: normalize/compileall OK, headless render probe of all three crash scenes, dev jump `--dev-mission8-crash` booted headless (timed out only as an interactive loop, no traceback), FILE_INDEX line counts 319->329 / 546->547, map bullet updated.

**PREVIOUS (2026-11-20): M8 Duty Capital Square / forest crash / Ridge overhaul (owner patch applied across 6 code/data files)** - new `cutscenes/m8duty_sets.py` (319 lines): cached `courthouse_square` (4152 faces, paved plaza + boulevard + 6 ministries + 6-column Palace of Justice), `courthouse_lights`, `crash_forest` (2611 faces), `ridge_forest` (2208 faces, sniper lane kept clear). `m8dutyfilms.py` (546 lines): crash split into crash_fire/crash_promise/crash_better with `solve_arm_safe` two-hand rifle handoff + world OS-12; epilogue uses a 42-strong mixed civilian crowd, crutches IK, dawn title over the pediment; liftoff_maru gains a pintle stanchion + smoother leap. `meta.M8_SCENES` + timeline `m8.d_crash` gain the two new crash scenes. `ridge3d.py` (564 lines): `ui.speechbox.draw_caption` typewriter captions, `_letterbox`, `body_hit`/`shot` SFX, `audio.fade_out_music(40)` on the presidential kill; `flow.music_tick` early-returns on `phase == "pres_down"`. **Necessary correction to supplied code:** `E.FUNERAL` is a 2-tuple `(x, z)`, not `(x, y, z)` - the new module normalises `CH = (E.FUNERAL[0], 0.0, E.FUNERAL[1])` and both `fx, fz = CH` unpacks became `CH[0], CH[2]`; the supplied dead `DS_UNUSED` import was omitted as instructed. Map bullet + FILE_INDEX (new m8duty_sets 319 row, m8dutyfilms 435->546, flow 254->256, meta 254->256, ridge3d 497->564) updated. Gates in requested order: normalize OK, compileall OK, `ae_timeline_check` OK (38), `ae_text_check` OK, `smoke --only m8` OK (matches 0 checks); also `--only mission8_duty,engine3d` OK, full `smoke --fast` **SMOKE TEST: OK** (162 registered takes, +2), `sync_arch_map --check` OK. Headless probe: all three sets build/cached, all 11 new/changed film scenes render at t=0/1200/3000, meta keys resolve, ridge captions/letterbox/pres_down draw OK. `check_boundaries` unchanged pre-existing E4 x2 + W1 89. Interactive: `python acaristan.py --dev-mission8-duty` (owner eyeball).

**PREVIOUS (2026-11-20): M8 Duty Last Flight hull-hit crash fixed (owner patch applied verbatim)** - `FlightScene.hurt_hull` assumed `src` was a 3-tuple: `_bullets_update` passes `b["src"] = (e["x"], e["z"])` (2-tuple) while `_rockets_update` passes `rk["p"]` (3-tuple), so the first bullet hit raised `IndexError: tuple index out of range` at `src[2]`; `missions/m8/systems.py` caught it and called `flight3d.force_finish("fallback")`, skipping the rest of the flight. Now `sx, sz = (src[0], src[2]) if len(src) >= 3 else (src[0], src[1])` before `R._yaw`. Map bullet (src-arity contract) + FILE_INDEX (flight3d 1470->1471) updated. Gates in requested order: normalize OK, compileall OK, `smoke --only m8` OK (matches 0 checks); also `--only mission8_duty,engine3d` OK, full `smoke --fast` **SMOKE TEST: OK**, `sync_arch_map --check` OK. Headless probe: direct hurt_hull with both (x,z) and (x,y,z) plus the real `_bullets_update` path (hull 100->97) all OK. Interactive re-check: `python acaristan.py --dev-mission8-liftoff` (owner eyeball).

**PREVIOUS (2026-11-20): M8 Duty Last Flight screenshot artifacts - 4 root causes fixed (owner patch applied verbatim)** - `flight_fx.py` + `flight3d.py` only. (1) Floating top-right LMG + diagonal grey pintle cable: `up = rg x f` returned -Y in engine3d's left-handed space, so `up_off=-0.225` lifted the gun above the eye; changed to `up = f x rg` (+Y), `fwd_off 0.44-0.04*ads`, `rg_off 0.175-0.135*ads`, `up_off -0.220+0.100*ads`, muzzle bore z 0.78->0.74. (2) Giant grey/white triangles over trees: removed `_searchlight_beam_mesh` (opaque layer-2 wedges) entirely and replaced with 5 additive `_fx.haze` puffs along `bdir = m_apply(tmat,(0,0,1))` at 2.2/5.2/9/14/20 m, dimming outward. (3) Frozen grey sticks over sky/roof: `draw_air_streaks` now takes `hyaw`, aligns to `-fwd(hyaw)`, phases by `now*hv`, keeps y near cabin altitude and uses a dimmer colour; `flight3d.draw` computes hpos/hyaw first and passes them (lawn speed 7.0->6.6). (4) 360-deg rocket HUD inversion: `RaidScene._project`'s behind-camera result is already camera-signed, so negating `(sx-cx,sy-cy)` on `not front` double-mirrored it; now use raw deltas and pick left/right/mid + top/bottom anchors so edge labels do not clip. Map bullet + FILE_INDEX (flight3d 1468->1470) updated. Gates in requested order: normalize OK, compileall OK, `smoke --only m8` OK (matches 0 checks); also `sync_arch_map --check` OK, `--only mission8_duty,engine3d` OK, full `smoke --fast` **SMOKE TEST: OK**. Headless probes: up=(0,1,0), gun local y=-0.220 (below eye), no beam mesh in `_CACHE`, 14/14 streaks aligned to -fwd and moving with time; full scene probe (begin+warm, estate/road, ragdolls, gunship crash, cp3/4) still OK. Interactive re-check: `python acaristan.py --dev-mission8-duty -liftoff` (owner eyeball).

**PREVIOUS (2026-11-20): M8 Duty Last Flight 12-issue overhaul (owner patch applied across 7 code/data files)** - new `duty/flight_fx.py` (621 lines: 360-deg open cabin + pintle, LMG heat/brass/flash, rockets+non-popping puffs, AA trucks+searchlights, fire3d explosions/debris, flares, radio mast, wind streaks); `flight3d.py` rewritten to 1468 lines (HEAT_SHOT 0.0165 / unlock 0.22, RMB ADS 62->38 FOV + 0.052 sens + 0.12 spread, 360-deg `R._wrap(gy)` traverse -68..+22 pitch, traveling enemy bullets + capped 2 interceptable 27 m/s rockets + missile chevrons, `death3d.Fall` ragdolls, gunship crashing/skidding/crashed + cook-off, cp0->1 banking mist handoff then continuous cp1->4 via `_advance_section`, GL lights/pools/wetness/height_fog, SETTINGS compliance); `m8dutyfilms.liftoff_maru` cabin whip + fire3d `crash_spin`/`crash_black`; liftoff/crash timelines gain `hard_cut`/`cut_to_play`; `flow.on_cutscene_done` skips `film_end()` for `liftoff`; `m8_audio` gains m8_missile_warn/m8_overheat PCM + methods. **Two necessary corrections to supplied code:** (1) the diff omitted `_project` but `_hud` calls it - borrowed `_project = R.RaidScene._project`; (2) `_settings_fx()` divided `SETTINGS.shake_scale` by 100 although `user_settings.py:70` already normalises it to 0..1 (would zero all shake) - now uses it directly. Also fixed `F3D._soft_halo` -> `_f3d._soft_halo` alias in m8dutyfilms. Map bullet + FILE_INDEX (412->435 m8dutyfilms, 1011->1034 m8_audio, 891->1468 flight3d, new flight_fx 621 row) updated. Gates in requested order: normalize OK, compileall OK, `ae_text_check` OK (7 known unused keys), `ae_timeline_check` OK (38 timelines), `smoke --only m8` OK (matches 0 checks) + `--only mission8_duty,engine3d` OK, unit 8/8, full `smoke --fast` **SMOKE TEST: OK**, `sync_arch_map --check` OK. Headless scene probe: begin+warm, estate/road frames, flares, 9 ragdoll kills, gunship crash, cp3/4 draws all OK. `check_boundaries` unchanged pre-existing E4 x2 + W1 89 (baseline 51). Interactive playtest: `--dev-mission8-duty` (full sequence), `--list-jumps` for a direct flight jump - owner to eyeball.

**PREVIOUS (2026-11-20): M8 Duty staircase HITBOXES rebuilt (owner root-cause patch, applied verbatim)** - two bugs in `mansion_world`. (1) STATIC's two staircase side boxes spanned `GF..FF+1.0` (0.8..6.2 m) from z 18..26 -> invisible 4.5 m wall above the sloped rail blocking bullets, LOS, camera boom and `_wall_probe_dist` (`wall_k`). Replaced with 16 sloped cheek boxes per side (`GF..yb+0.14`), 16 sloped handrail boxes (`ya+0.82..yb+0.97`), 15 individual balusters (`k>0`, shots pass between them) and bottom/top newel posts matching `mansion_set` (`GF..GF+1.35` / `FF..FF+1.29`). (2) STATIC had NO boxes under the steps: added `_STAIR_RAY_BOXES` (22 boxes x[-3,3] z[18,26] y `GF..GF+(i+1)*dy`) + `_STAIR_RAY_BW` and `_stair_ray_hit(o,d,best)` (AABB-prefiltered, `_ray_box` per box), wired into `segment_blocked` in both `los3d` branches and into both `ray_hit` branches. Walking deliberately untouched: `_STATIC_BW` + `FLOORS` smooth ramp (`surface_y`/`slide_capsule`, `STEP=0.6`) still own traversal. Patch caveat honoured: the removed comment was the short `# staircase sides`. Map bullet + FILE_INDEX line count (492->544) + buglog `bug-m8-mansion-stair-hitboxes-20261120` added. Gates: normalize OK, compileall OK, `smoke --only m8` OK (matches 0 checks) and `--only mission8_duty,engine3d` OK, unit 8/8, full `smoke --fast` **SMOKE TEST: OK**, `sync_arch_map --check` OK. Headless probe: no flat wall remains, 22 step boxes, downward ray at (0,22) hits step top y=3.20, rail-top rays climb 2.15->5.90 m (all <6.2), LOS blocked at y=1.5 / clear at y=7.0, `surface_y` ramp smooth. Owner to eyeball `--dev-mission8-mansion --m8-cp=2` (interactive; the `--dev-mission8-duty -mansion` in the verification block is not a real flag).

**PREVIOUS (2026-11-20): M8 Duty Grand Hall staircase rebuilt (owner root-cause patch, applied verbatim)** - four fixes in `mansion_set._interior_hall` plus new `_sloped_wedge(x0,x1,z0,z1,y_bot,y_top0,y_top1,col,layer=2)` (axis-aligned 6-quad Mesh, sloped top). (1) The 22 steps were full-height alternating marble_a/marble_b boxes spanning +/-STAIR_X -> zebra-striped sides + coplanar z-fighting; now one full-width marble_b base wedge + separate marble_b riser / marble_a 0.05 m tread boxes. (2) Balusters/rail/newel at x=+/-(STAIR_X+0.2)=+-3.2 had no cheek under them: added sloped plaster wedges at +/-STAIR_X..STAIR_X+0.36 (matches `mansion_world` colliders), a TRIM stringer and 15 intermediate balusters. (3) GOLD rail moved from mid+0.95 to mid+0.90 so it meets the upper `_balustrade` at FF+0.90; stone+GOLD newel posts added at BOTH STAIR_Z0 and the previously missing STAIR_Z1=26.0. (4) Red runner now wraps risers+treads with 0.30 m gold borders at x=+-1.75 (matches the hall runner). Map bullet + FILE_INDEX line count (1294->1331) + buglog `bug-m8-mansion-stair-floating-balusters-20261120` added. Gates: normalize OK, compileall OK, unit 8/8, `smoke --only m8` OK (matches 0 checks) and `--only mission8_duty,engine3d` OK, full `smoke --fast` **SMOKE TEST: OK**, `sync_arch_map --check` OK. Headless probe: cheek wedges wind outward 6/6, hall 12358 faces all finite. Owner to eyeball `--dev-mission8-mansion --m8-cp=2` (interactive). The command in the owner's verification block (`--dev-mission8-duty -mansion`) is not a real flag: the dev-jump is `--dev-mission8-mansion --m8-cp=2`.

**PREVIOUS (2026-11-20): ARCHITECTURE_MAP.md slimmed 2612 -> 1035 lines (-60%)** - docs-only + generator/hook change. (1) ~25 PR-style worklog bullets in §3/§4.3 (superseded ragdoll/gait passes, perf passes, GPU Phase 1, Andrei/portrait/door-kick diaries) moved verbatim to `docs/worklog.md` under a dated section, replaced with ~9 dense live-invariant bullets (borrow hooks, HDR scoping, `_run_bloom`, `add_resident` LRU `|{key}`, MultiFloorNav invalidation, `in_security_room`, REV owns `scene.hold`, portrait -Z winding). (2) §20/§21/§22 catalogs + dev-jump table moved to new `docs/FILE_INDEX.md`; §20.1 monolith anchor table stays in the map for `ai_bundle.py`. (3) `<!-- AUTO:sigs -->` trimmed from 15 files to the 9 high-leverage ones (dropped m7world3d/m5fx3d/m6fx3d/chase_set/mesh importers) and trivial core.py math hidden. (4) §19 plans list condensed; header/Contents point to the split. Generator `tools/sync_arch_map.py` now writes map + FILE_INDEX separately (`sync_map`/`sync_index`, checks both); `.githooks/pre-commit` stages FILE_INDEX.md too. Gates: `sync_arch_map --check` OK, `map_assets3d` OK, compileall OK, `ae_normalize --changed` OK, full `smoke --fast` **SMOKE TEST: OK**. Note: §6/§17 bundles and §13-16 tables were kept intact (live task-routing, not worklog/catalog) - the 50-65% reduction target was already met. No game code touched.

**PREVIOUS (2026-11-20): M8 Duty president portrait now the canonical 2D house look (owner patch, applied verbatim)** - `_render_president_photo` drops the headless 3D-bust render + chroma key + square `scale()` mangling and instead calls `engine.anim.figure_kit.draw_character(canvas, "president", cx, foot_y, scale=avail_h/188, facing_right=True, t=0, look=0)` at true w/h aspect (`ph` 64→96, `pw=max(56, round(96*w/h))`), with a paint-lifted lit studio backdrop + three concentric warm halos, darker crimson drapes with gold piping, a heavier riveted nameplate and a fixed 18/14 px seal. Fixes the squished head, chewed-up eyes/suit and dark-on-dark mud in one pass; same `SPECS` look as the 2D cutscenes/3D rigs. Removed now-unused `Light`/`SoftwareRenderer` imports and local `humanoid3d` import. Gates: normalize OK, compileall OK, `test_m8_duty_mansion` 8/8, `smoke --only m8` OK (matches 0 checks) + `--only mission8_duty,engine3d` OK, full `smoke --fast` **SMOKE TEST: OK**, `sync_arch_map --check` OK (auto line count 886→877 patched directly). Headless probe shows a clean face/suit/tie on a bright backdrop with all 200/200 centre-band pixels painted. Map updated. Owner to eyeball `--dev-mission8-mansion --m8-cp=1` (interactive).

**PREVIOUS (2026-11-20): M8 Duty mansion portraits unhidden (owner root-cause patch, applied verbatim)** - two causes. (1) `mansion_props.president_portrait` wound its canvas `m.face` quads `[(px1,py1),(px1,py0),(px0,py0),(px0,py1)]`: with `py1<py0`/`px0<px1` the normal `(b-a)x(c-a)` is `(0,0,+W*H)` (+Z, into the wall), so with `double=False` BOTH GL and Software backface-culled 100% of the painted surface (only empty gilt boxes showed); reversed to `[(px0,py1),(px0,py0),(px1,py0),(px1,py1)]` to match `box()`'s -Z front. (2) `mansion_set._interior_hall`'s two back-wall portraits at x=+/-2.6 sat inside the solid grand staircase (`STAIR_X=3.0`, z 18..26); moved to +/-4.1 on the open back-wall piers. Test `test_m8_duty_mansion` now asserts every `z=-0.028` canvas quad has a -Z normal, renders from -Z (non-magenta centre) and builds the hall. Gates: normalize OK, compileall OK, unit 8/8, `smoke --only m8` OK (matches 0 checks) and `--only mission8_duty,engine3d` OK, full `smoke --fast` **SMOKE TEST: OK**, `sync_arch_map --check` OK. Headless probe confirmed the canvas renders fully (200/200 centre-band px non-background) and both portraits peek out on the piers. Map updated; buglog `bug-m8-mansion-portrait-backface-cull-20261120`. Owner to eyeball `--dev-mission8-mansion --m8-cp=1` (interactive, no auto-exit).

**PREVIOUS (2026-11-20): M8 Duty study door-kick, estate furniture & presidential portrait** - owner supplied three successive patches; all applied across 6 files + map + test. (1) New `duty/mansion_props.py` owns cached door/furniture meshes; `mansion3d` replaces the instant study-door open with a 0.78 s breach (`_step_study_kick`, `_door_kick_pose` tucking the OS-12/Fallow via `R._wall_down_hold`, camera fov punch, splinters bouncing on `surface_y`, input/fire gating, wave 5 + `m8_door_kick` at 0.25 s); `mansion_set` bakes new doors/trims/furniture, `mansion_world` gets matching colliders, `draw_dynamic_props(study_open_u=)` swings the hinged leaves. (2) `_portrait()` now calls `MP.president_portrait` across the whole estate, then (3) that portrait became a flat 2D studio photograph in a 4 cm 3D gilt frame: a one-time headless `SoftwareRenderer` render of the canonical `cast3d.humanoid3d("president")` bust at `yaw=-24` is composited with crimson drapes, the baked `art.m5.presidential_crest` seal and a 3x5 "S. RETARDOVICI" brass nameplate, then `_merge_rects` bakes it into coplanar quads (342 on the 2.2 m canvas). **Fixes to owner-supplied code:** `round_side_table()` returned the stale cache miss `got` (None) instead of `m` - would crash `_bedroom`; the new test called `sc.update()` with `_active` still False - now sets it True; `SoftwareRenderer.flush(bg=)` is only a GL hint so the bust Surface is now explicitly filled with the chroma key; and the canvas quads were wound +Z (would shade ~40% too dark) - reversed to -Z. Gates: normalize OK, compileall OK, `test_m8_duty_mansion` 8/8, smoke `--only m8` + `--only mission8_duty,engine3d` OK, full `smoke --fast` OK, `ae_ci --quick` only the documented pre-existing reds (E4/W1 89, global names, D4/D6, stale bake, unit reds), `sync_arch_map --check` OK. Map updated. Owner to eyeball `--dev-mission8-mansion --m8-cp=3` (kick + furnished rooms + portraits).

**PREVIOUS (2026-11-20): Andrei death / blood / pistol polish (M8 Duty)** - owner's exact patch applied across 5 files + map + test. (1) `mansion_brain`: player timings `(1.50, 2.95, 3.55, 4.15)`, `trigger_andrei_death` records `shot_yaw`/`had_gun`/`shot_pos`. (2) `mansion3d`: eased `shot_yaw->90` over 0.40 s, one jolt + 4-stride stumble (no double ease); flush S/H-space blood/char decals via `hum.pose_world()` (`_head_wound_mesh` replaces the 0.14 m cube); shrinking DEBRIS/DUST droplets, player-only multi-lobe floor puddles at shot/stumble/rest spots, misfire no longer spawns a gunshot puddle; ballistically dropped pistol rests on `GF+0.032`. (3) `mansion_set`: `pistol_mesh()` loads `pistol.mesh.json` with 8-box fallback; intro braced `R._held`. (4) `gl_sprites._DECAL_FRAG` sharpens `DKIND_BLOOD`. **One owner-test deviation:** the supplied `assertAlmostEqual(off2[0], ANDREI_RACK_DX, places=3)` at `age == hit_s` fails by 0.0077 m (pinned shake owns that frame, ±0.025 m) - changed to a 0.03 m tolerance with a comment. Gates: normalize OK, compileall OK, `test_m8_duty_mansion`+`test_gl_composite` 13/13, smoke `--only m8` and `--only mission8_duty,engine3d` OK, full `smoke --fast` OK, boundaries unchanged pre-existing E4/W1 89. Map updated. Owner to eyeball `--dev-mission8-mansion --m8-cp=1` (player-shot vs misfire).

**PREVIOUS (2026-11-19): gameplay sweep (Alex-well class bugs)** - 6 fixes, uncommitted:
M8 trap checkpoint retry restores both guns' ammo (`_cp_snapshot`); trap/mansion `_loot` leaves
the body's ammo when both reserves are full; mansion `near_revive` same floor only; trap kiosk
gate moves Bodi to post 2 like `_clear(1)`; M1 hotwire "not yet" E no longer eats the hotwire
tutorial (own flag `hotwire_not_clear_said`); M1-M5 pickups at full stay on the ground.
Tests: `tests/unit/test_gameplay_sweep.py` (9, all fail/error on old code), smoke
`m1_hotwire_tutorial_after_early_e`. Gates: compileall, smoke `--fast` OK, sync_arch_map OK.
Pre-existing reds untouched: `test_m8_trap_mechanics` smoke-canister + guard-truck tests.
Not eyeballed in game. Map: ARCHITECTURE_MAP "Gameplay sweep (2026-11-19)"; buglog `*-20261119`.

**PREVIOUS (2026-11-19): physical-stride walking upgrade across 3D combat, 2.5D and films** -
owner's exact 9-file patch applied verbatim (`engine/anim/rig3d.py`, `m7/raid3d.py`,
`m8/revenge/trap3d.py`, `m8/duty/mansion3d.py`, `m6/yard3d.py`, `m1/draw3d.py`,
`missions/walk3d.py`, `cutscenes/m6world3d.py`, `cutscenes/m7world3d.py`) + map +
one obsolete unit assertion. One necessary addition: `locomotion_pose` keeps
`s = math.sin(phase)` because the patch's new `spine_r` term still uses `s`.
`rig3d`: `_cycle_len` (1.16 m crouch, else 1.38..2.00 m by speed/sprint) makes
`LayeredAnimState.stride_phase` advance by ground distance (`stride_gain/2` now a
cadence factor); `_leg_cycle` replaces symmetric `sin` legs with asymmetric
heel-strike/loading-shock/midstance-vault/toe-off/swing plus pelvic `body_r`,
lumbar `spine_r` counter-tilt, athletic idle and a 0.850..0.878 m CoM target;
`compose` finally consumes `secondary` inertia and stabilises head. `_held`/
`_shotgun_hold` sync `rifle_y` to the twist delta; new `raid3d._sprint_carry_hold`/
`apply_sprint_carry` give a cached Fallow 12 / OS-12 high-port sprint carry
(prewarmed in Raid/Trap/Mansion `_warm`), with K-9 stride bounce in `yard3d._gun_frame`.
Guards/allies in all four 3D scenes phase from distance travelled (yard accumulates
`_gphase`); Trap's catwalk `_move` now runs `LayeredAnimState`. 2.5D `_motion` in
`m1/draw3d` + `walk3d` keeps a 7-slot cache with `STATE.dt`; `WALK_RAD_PER_M` retired,
`_gait`/`_person` blend into `locomotion_pose` instead of `pose_run`. Films:
`m6world3d.walk` adds ankle/head/elbow follow-through while keeping leg IK and
`body_r=0` (walk_slip < 1 mm); `m7world3d.walk_pose` delegates to `locomotion_pose`.
Gates in requested order: normalize OK, compileall OK, api snapshot OK (92/676 +0),
hold OK, unit discover 625 = 5F/6E (same pre-existing set; the only new failure was
the obsolete `test_engine_anim` idle-`lhip_p`==0 assertion, updated to compare
`locomotion_pose(0,0,0)` because the new idle stance is deliberately non-zero),
targeted smoke `--only m1,m6,m7,m8` OK. `check_boundaries` pre-existing E4 credits +
W1 89 (this patch adds no shared->mission edges). `smoke --fast` only the 3
documented pre-existing reds (`mission5_shadow_finale`, `mission4_cinematic_arrest`
fade_out_music fakes, `mission8_vertical_slice` phase "clear"). `sync_arch_map`
regenerated idempotently; ARCHITECTURE_MAP bullet added. Owner still needs the
in-game eyeball: --dev-mission7-raid / --dev-mission8-trap / --dev-mission8-mansion /
--dev-mission6-yard, --dev-walk, --dev-m1-game.

**PREVIOUS (2026-11-19): M7 raid - you can free Alex under the fallen well beam again** - root cause: the shared-revive rollout added `REV.step(self, dt, None, False, ...)` to `m7/raid3d._hold()`'s pinned-Alex branch just to decay a leftover Bodi revive animation; `revive3d.step()`'s inactive (`who is None`) path zeroes `scene.hold`, which Alex's beam-lift timer shares, so hold reset to one frame's `dt` every frame and never reached `HOLD_S["alex"] = 1.6`. Fix: save/restore `self.hold` around that `REV.step` call; `REV.step` and Bodi/M8 callers untouched. Added `M7RaidTests.test_holding_e_frees_pinned_alex` - verified it FAILS on the buggy code (hold 0.0167 after 30 frames) and passes with the fix. Gates: focused unit 30/30 OK, `smoke --only m7` OK, compileall OK, ae_normalize dry OK, `sync_arch_map --check` OK; final `smoke --fast` shows only the three documented pre-existing reds (M5 shadow finale + M4 cinematic arrest `fade_out_music` harness fakes, M8 vertical slice phase 'clear'). Map updated.

**PREVIOUS (2026-11-19): 3D frustum culling across engine3d + heavy sets** -
owner's 8-file patch applied verbatim except ONE owner-approved one-line fix
(see below). `engine3d/core`: `frustum_cull`, `visible_frustum`/`visible_ortho`,
sphere culls on shadows/sprites/lines. `engine3d/gl`: baked `Obj`s >32 m split
into 32 m XZ slices; per-pass culling (main/sun-ortho/spot) in
`_visible_static_runs`/`_pass_cull_fn`; resident chunks culled + 128-entry LRU;
rigs/dyn/sprites/lines/lights/pools culled with `culled_*` stats.
`m6world3d.pack_memo_end` splits live memo into 24 m chunks. Mansion set bakes
shell/hall/rooms/terrace/grounds/surroundings separately (Early-Z preserved);
mansion3d/raid3d/yard3d skip off-screen ragdolls, Andrei, cash, scorches,
car FX, Volkov, pig. 2D untouched; `r.frustum_cull=False` opts out.
**Owner-approved deviation:** verbatim patch hard-crashed M6 yard on frame 1
(`InvalidObject ... render`): when a frame queues >128 memo chunks (yard = 196),
the new LRU key is not yet in `live`, so the VAO just created is evicted+released
and then queued. Fix: `live = {id(e[0]) for e in self._res_draw} | {key}` in
`add_resident`. Gates: normalize/compileall OK, `engine3d_check` 5.71% parity OK,
smoke `mission6_vertical_slice,engine3d` OK, `ae_bench_scenes` all 9 scenes run,
full `--fast` (3 pre-existing reds), unit discover 624 (5F/6E unchanged),
boundaries E4/W1 89 unchanged. Map updated.

**PREVIOUS (2026-11-19): M8 Mansion 3D nav/fragment perf pass** - owner's exact
6-file patch applied verbatim. (1) `engine/collision/nav.py`: `MultiFloorNav` gains
`_pulled_cache` (string-pulled waypoints), `_nbr_cache`/`_static_neighbors`
(static neighbor geometry) and a `_blocked` bytearray synced once per `_dyn_ver`
by `_sync_blocked()`; `_layer_step_raw` split out; all caches invalidated in
`set_dynamic_boxes`/`set_dynamic_circles`/`add_link`. (2) `gl_post._ATMOS_FRAG`
gates SSR on `refl_w > 0.08`. (3) `mansion3d`: `_warm()` now prewarms guard holds,
car/chandelier meshes and the ~12k-cell `world.nav()`; warm errors print a
traceback; `marble_refl` only inside on the ground floor; `_draw_enemies` reuses
one `_OneEnemy` stand-in. (4) `mansion_brain`: `nav_at` throttles + `door_locked`
skip in `_steer`/`_walk_ally`, cp-0 ally follow point clamped to `GATE_Z+1.2`.
(5) `mansion_set`: `money_bundle(..., detail=False)` for baked pallets, grass
seg 10->40, `_grounds` baked last for Early-Z, `house_lights`/`pools` `near=`
cull to 6/10 fed from `frame()`'s `tgt`. (6) `mansion_world`: `_dyn_box_aabbs`
cached and reused by `ragdoll_boxes`/`nav`/`move`, plus `_LOS_STATIC_BW` for
`los3d` static rejection and `_STATIC_BW.ray()` for short `ray_hit` probes
(owner's follow-up hunks, applied verbatim). Gates: normalize OK,
compileall OK, nav + m8_duty unit tests OK (`test_gl_composite` 6/6),
`engine3d_check` 4.14% OK, smoke `mission8_duty,engine3d` OK. Map updated.
`ae_bench_scenes` mansion 14.45 avg / 9.93 p50 ms (GL, 90f). Final gates show
ONLY pre-existing reds: `smoke --fast` = `mission8_vertical_slice` + the two
`fade_out_music` harness fakes; unit discover 624 = 5F/6E (ragdoll jitter
3.89>0.05 in CapsulePhysicsTests - untouched by this patch, all nav tests pass;
m5 Channel.id x2, m8 chase font-quit x2, m8 trap smokes/truck, raw-loads,
m6 exposure 173>170, m8 chase silhouettes 8!=10, pytest missing), boundaries
E4 ui.credits + W1 89 (the only W1 edge in a touched file is the pre-existing
`engine3d.gl_post -> missions.m1.grade3d` lazy import). No new reds.
**Known edge case, owner chose to KEEP VERBATIM:** the new short-`ray_hit`
fast path uses `BoxWorld.ray()` which returns the FIRST hit (t=0 when the origin
starts inside a box); the `1e-4 <` guard drops it without checking the next
box, so 44/1323 realistic downward probes returned a farther hit than the
legacy scan (e.g. (-12, 2.25, 26) fast 4.27 / legacy 1.80). `los3d()` is fully
equivalent (0/2000 random probes). Documented in ARCHITECTURE_MAP.md; no code
change.

**PREVIOUS (2026-11-19): M8 Andrei hitscan room-entry guard** - owner supplied exact
patch applied verbatim across 4 files + map + buglog. Root cause: `mansion3d._fire`
tested Andrei's spheres whenever state was `idle`/`intro` with no room-entry guard,
so stray Grand Hall / front-door rounds through the open 2 m `BACK_Z` doorway
(x -7..-5) could trigger `trigger_andrei_death(cause="player")` before the player
entered the security room; `mansion_world._static` also lacked colliders for the
rendered doorway lintels. Fix: `mansion_brain.in_security_room(x,y,z)` is the single
interior-bounds test, reused by `_andrei_update` and by `_fire`'s `can_hit_andrei`
(intro always hittable, idle only from inside the room); `_fire` seeds
`andrei_zone/end/dd` up front instead of `locals().get()`; added the two BACK_Z
lintel colliders. New regression test
`test_andrei_cannot_be_shot_while_idle_from_outside_room`. Gates: normalize OK,
compileall OK, unit 6/6 OK, smoke --only m8 OK. Map + buglog updated. Note:
`--only m8` matches ZERO checks (names contain "mission8", not "m8"); the real
`--fast` gate shows three PRE-EXISTING reds unrelated to this patch -
`mission8_vertical_slice` (`assert sc.phase == "climb"` yields "clear"; confirmed
by reverting all four edits and re-running the isolated check - still fails),
plus the known `mission5_shadow_finale` / `mission4_cinematic_arrest`
`fade_out_music` harness fakes. Duty itself (`mission8_duty`) is green.

**PREVIOUS (2026-11-18): hit-context death upgrade (14 files)** - owner's exact
patch applied verbatim across physics.py, rig.py, m6world3d.py, death3d.py and
all four 3D combat scenes/worlds/brains. Soft spine/neck range links, ribcage /
shoulder / hip / neck constraints + wall-slump friction, hit-aware active poses
(head whip, shotgun/overkill punch, gut/leg/melee, catch-step, bracing, head
settle), dropped-rifle rigid body via `fall.draw_gun(r)`, `Fall` hit-context
kwargs and `ragdoll_boxes()` on all worlds; no caller contract broken.
Gates: normalize/compileall/API snapshot OK, boundaries pre-existing E4/W1,
smoke --only m6,m7,m8,engine3d,collision OK, ae_ci --quick pre-existing reds.
**TWO NEW REDS FOUND - owner decision needed:** (1) headless probe: the new
single-node constraint pushes in `_apply_anatomical_limits()` are not
`prev`-compensated and inject momentum - settled root drifts 2.5 m at realistic
push 0.3 (5.8 m at push 1.0, 0.67 m at zero push); runtime monkeypatch disabling
the method drops drift to 0.003-0.25 m. (2) unit discover now 5F/6E (was 4F/6E):
`test_debris_and_ragdoll_collide_with_walls_and_drop_off_ledge` fails, chest
y=1.43 (expected <0.45) - the ledge-drop/ragdoll constraint interaction.
Map updated with both anomalies; no fix applied (verbatim patch preserved).

**PREVIOUS (2026-11-18): active-ragdoll muscle tone** - owner's exact patch to
`engine/collision/physics.py` + `cutscenes/death3d.py`. Pure Verlet lost all
tone on frame 1 (instant limp sacks); `Fall` now drives `RagdollBody` with
damped PD springs toward authored reactions before collapsing: `_active_pose`
returns stagger/clutch/kneel/buckle pose + yaw and separate upper/lower tone
envelopes (0.28 s, knee-drop 0.54 s), `_apply_muscle_tone` pushes nodes via
`prev -= dv*h` (260/240 stiff, 28 damping) and gives pelvis support only when
a foot/knee is within 0.18 m of the floor (so truck-bed/catwalk pushes lose
footing immediately). Track 3 fires a one-shot topple at a>=0.38 s; blast
kills skip tone. `RagdollBody` drag 0.962 and ground rebound 0.04 make limbs
thud/drape. Impulses softened (push 1.1-2.8, less launch). Headless 40-fall /
6 s probe: root y 0.00, max drift 0.138 m, 0 nonfinite (rest forced at 4 s).
Gates: normalize/compileall OK, boundaries pre-existing E4/W1, API snapshot
OK (92/676), unit 614 same 10 pre-existing reds, smoke --only m6,m7,m8 OK.
Map updated; no caller/engine3d changes.

**PREVIOUS (2026-11-18): ragdoll-bone bridge** - owner's exact three-file patch;
no mission caller touched. `physics.py`: `RagdollBody._apply_anatomical_limits()`
knocks knees onto a backward 1-DOF hinge plane and stops backward elbow snap,
called per constraint iteration. `engine3d/rig.py`: new `_basis_xy`/`_col_x`
helpers, `Humanoid.ragdoll_nodes()` (15 world nodes, no chest-Z bias) and
`Humanoid.places_from_nodes()` (orthonormal slot matrices with socket
continuity, scale/PART_FB preserved, boot-floor pitch clamp); `pose_world`/
`build` accept `{"_places":...,"_joints":...}` and skip `_placements` and the
`-miny` auto-grounding shift (GL root `(0,0,0)`). `death3d.py`: `Fall` seeds
the ragdoll from `ragdoll_nodes`, zero-velocity depenetrates against boxes,
applies track/blast impulses, sub-steps `rag.step(h<=1/60, iters=6)`, tracks
`fall.chest`, caches `rest` as a `_places` pose, and re-floors the cached root.
Headless 40-fall / 6 s probe: root y 0.00, max drift 0.116 m, 0 nonfinite.
Gates in requested order: normalize OK, compileall OK, boundaries pre-existing
E4/W1 88, api snapshot OK (92/676 +0), unit 614 same 10 pre-existing reds,
engine3d parity OK, smoke --only m6,m7,m8 OK. Map updated (new authoritative
ragdoll-bone bridge bullet; prior death3d bullets marked superseded).

**PREVIOUS (2026-11-18): authored death-fall rewrite** - owner's exact patch to
`cutscenes/death3d.py` only (physics.py RagdollBody fixes stay, untouched).
The 15-node ragdoll inversion through Humanoid's Euler hierarchy kept
propping corpses up (body_p -30..-52 deg, lhip_p 0 / lkn 6, pw_y 0.32-0.42 m,
upright sitting), so `RagdollBody`/`_world_joints`/`_pose_from_ragdoll` and the
vector helpers are removed. `Fall` now returns to authored `death_pose` +
`_flop` with per-slot variation (yaw jitter, head/shoulder/elbow, track-1
hip/knee), advances the root by ankle change + clamped push + blast velocity
through `slide_capsule` (plus a second chest-vs-wall pass), applies radial
blast throw and ledge gravity with 0.16 restitution, and latches `rest` only
when grounded with both velocities near zero. Headless 40-fall / 4 s / flat
probe: root y 0.00, drift 0.00, yaw jump 0.00, 0 nonfinite, 40/40 rested.
Gates: compileall, normalize, sync map, smoke --only m6,m7,m8 OK; unit
discover 614 with the same 10 pre-existing reds; boundaries unchanged
pre-existing E4/W1 88. Map rewritten (prior death3d ragdoll bullets marked
superseded); no physics.py or data changes.

**PREVIOUS (2026-11-18): death-fall geometry pass applied** - owner's exact patch
to `engine/collision/physics.py` + `cutscenes/death3d.py` on top of the
slide/roll fix. Four causes: (1) `pose_world` auto-grounding lifted corpses
0.5-0.75 m because clamped/relaxed limbs poked -0.50..-0.89 m below the pelvis
and `max(min_node_y - 0.04, pel[1] - root_0[1])` launched the root; `Fall.at`
now sets `clear = pel[1] - min_node_y + 0.04` and binary-searches 7 steps over
body_p-plane-safe knees/hips/shoulders. (2) `rx_anim/rz_anim` added `push*k`
then snapped back to the ragdoll pelvis (lunge + rubber-band); push term removed,
blend_rag now 0.06..0.30 s. (3) rig.py's chest Z +0.08 biased `up` 12.5 deg and
`asin/atan2` flipped yaw/body_r 180 deg when `up[1] < 0`; `up` now comes from
pelvis->mid-shoulder, gimbal solved from `(uh, up[1], right[1])` with new blend
`_s(0.80, 0.94, |fwd[1]|) * (1 - _s(0.55, 0.85, |right[1]|))`, pitch re-solved
in the clamped roll plane. (4) forward falls pinned feet (all-fours tenting,
legs crossing); added cross-hip min distances (0.40 m) and chest+head impulses
with upward knee/foot counters. Headless 40-fall / 3 s / 180-frame probe:
max settled height offset 0.04 m, drift 0.027 m, yaw/roll step 3.4/4.2 deg,
0 nonfinite. Gates: compileall, normalize, sync map, smoke --only m6,m7,m8 OK;
unit discover 614 with the same 10 pre-existing reds; boundaries unchanged
pre-existing E4/W1 88. Map updated; no new asset/baseline changes.

**PREVIOUS (2026-11-18): ragdoll slide/roll regression fixed** - owner's exact
patch to `engine/collision/physics.py` + `cutscenes/death3d.py`. Cause 1: ground
friction was latched only from `on_surf` on the last constraint iteration (the
links leave `p[1] >= fl`), so landed nodes got no friction and never slept.
Now a per-step `surf_hit` set (floor/box tops + `p[1] <= surf_y + 0.005`) gets
`k_f = 0.58**(h*60)` friction ONCE after the loop and feeds `grounded`. Cause 2:
`_limit_joints()` (5x/step below 7 landed nodes) shifted single child joints with
no parent reaction or `prev` compensation - a reactionless motor catapulting
grounded legs; removed it with `_shift`/`_RAGDOLL_LEGS`/`_LIMIT_STEP`/
`_LANDED_NODES` (rig limits stay in `_pose_from_ragdoll` and `_RAGDOLL_MIN/MAX_DISTS`).
Cause 3: death3d's 4.0-4.5 m/s single-shoulder impulses and early gimbal blend
zeroed `body_r` at 71.8 deg pitch; gimbal is now `_s(0.985, 0.998, ...)`, the
impulses are rebalanced (chest/lat/knee, 1.5 m/s side), and rest also needs
`a >= land + 0.5` so a corpse cannot latch mid-air.
Gates: compileall, normalize, sync map, focused collision 17/17, smoke --only
m6,m7,m8 OK; unit discover 614 with the same 10 pre-existing reds; boundaries
still the pre-existing E4/W1 88. Map + buglog updated.

**PREVIOUS (2026-11-18): M4 station foyer sealed** - one-line fix in
`m4/maps.py`: `FOYER` (35,18,3,2) instead of (35,18,3,3). It is carved by
`_carve_station_interior` inside `_street_grid`, so the old 3 rows overwrote the
station block's south wall on street row 20 at cols 35-37; now row 20 stays
solid "C" with colonnade windows and the gold door (34,19) is the only way in.
Regenerated `levels/m4.street.level.json` + `assets/baked/m4/` (commit with
diff). Gates: level_export OK, bake OK, normalize OK, compileall OK, level_check
OK, bake --check OK, smoke --only mission4 all OK except the known pre-existing
`mission4_cinematic_arrest` harness fake. Headless tile probe confirms row 20
cols 35-37 = C, rows 18-19 cols 35-37 = F, door (34,19) = D. Map updated.

**PREVIOUS (2026-11-18): M4 shop oscillating wall fan** - small follow-up to
`m4/draw3d.py` only: the mid-room 3-blade ceiling fan is replaced by a
wall-mounted fan at (36.92*S, 2.10, -35.18*S) on the north interior wall above
the counter. Static mount bracket boxes in `_corner_shop`; `_fan_mesh` split into
`_fan_cage_mesh` (guard cage) and `_fan_blades_mesh` (radial 4 blades via
`rot_z`), both placed at the same pos with `yaw=32*sin(t*1.3)` oscillation and
blade `roll=t*480` spin, `static=False`. Gates: normalize OK, compileall OK,
smoke --only mission4 all M4 checks OK except the known pre-existing
`mission4_cinematic_arrest` harness fake; both new mesh builders produce valid
meshes (cage 42 faces, blades 30). No level/bake data changed. Map updated.
Owner to eyeball --dev-mission4-game.

**PREVIOUS (2026-11-18): M4 shop pass 2 - roomy 3x4 room + live animations** -
owner's follow-up on the same five `m4` modules, applied after pass 1. Bug 1:
distance-only prompt/loot let you search the counter through the north wall;
both `flow.handle_interact` and the HUD tag now require `_in_corner_shop()`.
Bug 2: the 2x2 kiosk was cramped behind a 7.1 m lintel; `deep_g` is now
(35,34,4,5) with `blk_s7` shrunk to one row, a double-wide (35,36)/(35,37)
shutter entrance, 3x4 `F` interior (36,35,3,4), "d" apron on row 33 / col 34,
`CORNER_SHOP_COUNTER_TILE=(37,35)` and an east-crate collider. `draw3d` splits
static `_corner_shop` from per-frame `_draw_corner_shop_anim` (rolling shutter,
stutter-neon NON-STOP, spinning fan, swaying pendant, glowing cooler, flickering
CRT, kettle steam, wagging/blinking cat, mag pickup); `_shop_cut_active` opens
the front walls from the sidewalk; `_put(..., static=False)` for animated bits.
`draw._draw_m4_corner_shop_2d` paints the 3x4 cutaway. Re-exported and rebaked:
`levels/m4.street.level.json` + `assets/baked/m4/` (commit with diff).
Gates in order: level_export OK, bake OK, normalize OK, compileall OK,
level_check OK, bake --check OK, smoke --only mission4: all M4 checks OK except
the known pre-existing `mission4_cinematic_arrest` harness fake. Headless probe
confirms D/D doors, 3x4 F floor, apron, colliders, and that looting is blocked
outside but works inside (same 58 px/70 px distances). Map updated. Owner to
eyeball --dev-mission4-game (shutter/fan/cat/CRT animations, sidewalk cutaway).

**PREVIOUS (2026-11-18): M4 human-scale blocks + enterable corner shop** - owner's
exact patch across `m4/{maps,world,flow,draw3d,draw}.py`. `_height` gives blocks
2.7+2.2*(storeys-1) m (station 8.2), `_windows` 2.2 m floor spacing + 1.70 m
shutters, `_cut_zone_for` scales the cutaway with wall height. `deep_g` -> (35,36,4,3)
with a "d" apron, west door D at (35,37) and a 2x2 "F" shop interior; counter
collider + `_shop_counter_pos`, `_in_corner_shop`, `m4_shop_visited/looted`,
Vasile's line, `_loot_corner_shop` (+1 K-9 mag, +3 supply, +40 HP or bandage),
`_corner_shop` 3D props/lights and `_draw_m4_corner_shop_2d` + "E - SEARCH
COUNTER" tag; rain treats "F" as dry. Regenerated `levels/m4.street.level.json`
and `assets/baked/m4/` (world_static_0 + bakeinfo) - commit with the diff.
Gates in order: level_export OK, bake --pack m4 OK, normalize OK, compileall OK,
level_check OK (data == legacy), bake --check OK, smoke --only mission4: all M4
checks OK except the known pre-existing `mission4_cinematic_arrest` harness fake
(`SimpleNamespace.fade_out_music`). Headless shop probe OK (door D, 2x2 F, apron,
collider, loot rewards). Map updated. Owner to eyeball --dev-mission4-game.

**PREVIOUS (2026-11-18): M6 sealed border doors** - owner's exact patch to
`m6/world.py` + `tests/unit/test_m6_campaign.py`. Perimeter `"D"` gates
(customs (15,0), noman (20,0)/(20,17)) were not in `M6_SOLID_CHARS` and
`Player.move` has no map clamp, so the player could walk out of the map.
`world._is_border_door(grid,col,row)` flags a `"D"` on row 0 / h-1 / col 0 / w-1;
`_floor_at` rejects it and `_parse_grid` adds a wall Rect, while interior doors
stay walkable. New `test_border_doors_block_leaving_the_map` passes (all three
gates + an interior customs floor tile).
Gates: compileall OK, normalize OK, m6_campaign -v 59 tests (new test OK; only
the known pre-existing face-exposure 173>170 red), smoke --only m6 OK. Map
updated. No in-game check requested for this one.

**PREVIOUS (2026-11-18): M6 2.5D textures + all-stage gate** - owner's exact patch
across `engine3d/{core,gl}.py`, `game/topdown3d.py`, `m6/{draw,draw3d}.py` and
`tests/unit/test_m6_campaign.py`. Root cause: `topdown3d.put` rebuilt every face
`(f[0..4], None, f[4])`, dropping M6's `("uv", slot, uvs)` tail, so GL packed
`f_tex=-1` (flat white). `put` now forwards `*f[5:]`, `Mesh.add` preserves face
tails, `gl._pack_faces` finds the UV tag at element 6 or 7 and keeps `fb` separate,
FRAG `eslot` -1.5 -> -1.25; `_gl_atlas` gets a 4-byte-aligned shelf, 1 px gutter
and a 0.01 UV inset. `_td3d_gate` now enables 2.5D for customs/noman/rail/boxcar
(`ACA_M6_RAIL_25D=0` opts rail out), and `draw3d._stage()` folds boxcar into rail.
Gates in order: compileall OK, normalize OK, m6_campaign -v (both new/updated
tests pass; only the known pre-existing face-exposure 173>170 red), m6_td3d_shots
wrote 9 frames incl. rail (visually textured), smoke --only m6 OK; extra
engine3d_check parity 4.14% OK. Map updated. Owner to eyeball
`--dev-mission6-game` / `--dev-mission6-rail` live.

**PREVIOUS (2026-11-18): corpses lie flat** - owner's exact patch applied to
`cutscenes/death3d.py`: `_pose_from_ragdoll` now derives the knee bend as a SIGNED
angle in the thigh's bend plane (project shin with `Tt`, then `atan2(-f_t[2],
-f_t[1])`, clamped 4..120) instead of unsigned `acos(dot(u,f))` - the rig has no
hip_y, so sideways legs on the floor read as +90 deg downward knees and tent-poled
the torso up on its toes. Gimbal blend `g` -> `_s(0.95, 0.995, ...)`, track-1 knee
impulse -> `(px*0.9, -0.25, pz*0.9)`, and `Fall.at` relaxes knees/hips/shoulders/
ankles toward rest when a flat torso would root > 0.20 m; `pel_y` bias -> -0.04.
Gates: normalize/compileall/smoke --only m6,m7,m8 OK, headless 20-fall settle
probe OK (worst pelvis 0.182 m, 0 nonfinite), unit discover 612 tests with the
same 10 pre-existing reds. Map updated. Owner to spot-check kills near vehicles
and ledges in-game (--dev-mission8-trap, --dev-mission7-raid).

**PREVIOUS (2026-11-18): leg hit spheres** - owner's exact patch applied to
`m6/yard_brain`, `m7/raid_brain`, `m8/revenge/trap_brain`, `m8/duty/mansion_brain`:
standing Guards gain pelvis (~0.72 m) + shin/ankle (~0.30 m) spheres beside
chest (index 0) and head (index 1), which keep their order for `yard3d`'s
`zi == 1` headshot test and `suppress()`; M7/M8 scenes use the `is_head` flag.
Truck gunners keep chest+head only (`e.get("truck") is not None`) so rounds
cannot pierce the truck bed. M6 downed/hide_low sets stay reduced; dogs unchanged.
Gates: normalize/compileall/smoke --only m6,m7,m8 all OK, headless four-scene
sphere probe OK, unit discover 612 tests with the same 10 pre-existing reds.
Map updated. Owner still needs the in-game dev-jump eyeball (yard/raid/trap/mansion).

---

## GAIT STRENGTH, RIFLES-UP, RAGDOLL LEDGES (2026-11-18)

Owner verified all four scenes and supplied exact fixes; applied verbatim.
Gait: locomotion_pose restores 26-34 deg thigh / 52-80 deg knee drive, powers
l_lift^1.15, broadens the lift bridge to walks (target_h 0.858+...), adds
stride-coupled spine_r. YardScene now runs LayeredAnimState. Rifles-up:
RaidScene._guard_pose (borrowed by M8 Trap/Mansion) and YardScene._guard_pose
use mask_pose(lower, aim/ready upper); _hold_cached and the rifle_p flinch run
for moving guards as well (probe: walking guard has rsh_p 22, rifle_p 28).
Ragdolls: max knee/foot spread constraints + rest ON TOP of box surfaces
(p[1] >= box_top - 0.05) stop splits and sideways launches off pillars;
trap_world.ragdoll_boxes() gives the sniper deck + 3 guardrails; Fall anchors
root to the ragdoll pelvis, relaxes ankles by face-up/face-down, caps hip spread
and varies impulses per slot.

Gates: compileall, normalize, api snapshot (92/676), sync map OK; 612 unit
tests with only the same 10 pre-existing reds; smoke --only m6,m7,m8 OK;
ae_bench_scenes all 90f OK (yard 16.1/trap 5.0/mansion 9.9/raid 5.8 ms);
walk span variation 3.8 cm, sprint 1.5 cm; ragdoll probe 0 nonfinite.
Boundary/ae_ci reds unchanged. Map updated.

---

## GAIT BOUNCE + RAGDOLL OVERHAUL (2026-11-18)

Owner traced both bugs and supplied exact fixes; applied verbatim (with the
permitted simplification of the identity-matrix multiply in `_pose_from_ragdoll`).
Gait: `locomotion_pose` now adds sprint-only positive `lift` compensating the
cosine leg-span shortening at stride splits (measured span+lift variation 0.025 m
walk / 0.016 m sprint, was ~0.20 m); hip swing/twist reduced; `pelvis_drop`
clamped; the discontinuous `_solve_leg` snap gated on `abs(foot L.y - R.y) > 0.03`
removed from RaidScene/TrapScene `_draw_player`. Ragdolls: `death3d._world_joints`
extracts all 15 nodes from `pose_world`'s `places` (slots 4/7/8/10/13/14) rather
than its 5-joint `joints` dict, so rest lengths match crouched/aiming/scaled
guards; `RagdollBody` gains shoulder/hip/knee separation + `_RAGDOLL_MIN_DISTS`
anti-origami constraints, smaller node radii, and capped impulses (push <=1.2,
track impulses <=3.8 m/s, no +2.2 upward launch); `_pose_from_ragdoll` rebuilds
`(pose, yaw)` from the full rig basis (no canned-pose pitch blending or pre-leg
`solve_arm`), blend starts at 0.04s and rest waits `land + 2.5s`; trap3d passes
`box_world` to its deaths.

Verification: 24 anim/collision tests OK, smoke --only m6,m7,m8 OK,
ae_bench_scenes all 90f OK, engine3d_check 4.14%, API snapshot stable,
sync/normalize OK, ragdoll probe 15 nodes / 0 nonfinite frames / smooth pitch
0->83 deg, pink probe still 0% magenta. Map updated.

---

## ANIMATION + COLLISION KERNELS AND GAMEPLAY WIRING (2026-11-18, Phases 1-2)

Both supplied phases applied. Phase 1 (pure engine): new engine/anim/springs.py
and rig3d.py (analytical springs, bone-masked pose mixer, velocity-coupled gait,
LayeredAnimState, FootIKSolver); new engine/collision/physics.py (slide_capsule,
DebrisPool, 15-node Verlet RagdollBody); MultiFloorNav/NavLink in nav.py;
capsule_contacts in boxes.py/mesh.py; re-exports; new test_engine_anim.py and
expanded test_engine_collision.py (24 tests OK). Phase 2 (gameplay): death3d.Fall
ragdoll seeded from live pose_world joints with IK limb draping; slide_capsule in
M7 raid_world / M8 trap_world / M8 mansion_world (Mansion keeps its 1 m ledge
guard and 0.6 m stair step_h); mansion_world.nav() shared MultiFloorNav over
FLOORS synced to dynamic doors/cars/helicopter, used by mansion_brain routing;
RaidScene runs LayeredAnimState/TurnLagTracker/FootIKSolver+solve_leg/DebrisPool.

Three corrections during application: (a) the supplied ragdoll applied ground
friction inside every constraint iteration (5x per frame), pinning bodies at
ledge edges -> friction now once per step (test_debris_and_ragdoll passes);
(b) mask_pose's frozenset default put a hash-seed-dependent repr in the public
signature, breaking ae_api_snapshot between processes -> default is now None;
(c) raid3d's two omitted imports (m_mul, solve_leg as _solve_leg) added, and
TrapScene/MansionScene (which BORROW RaidScene methods by assignment rather than
subclassing) now also borrow _anim_ctl, otherwise borrowed _move/_player_pose/hp
raise AttributeError in M8.

Gates: compileall, ae_normalize --changed --apply, ae_api_snapshot record+check
(92 modules, 676 names, stable across processes), sync_arch_map --check,
engine3d_check (4.14%), 24 new engine tests OK, smoke --only m6,m7,m8 OK,
ae_bench_scenes all 90f OK (raid 4.95 ms, trap 4.22, mansion 6.69, yard 12.1).
Full unit discover 612 tests: same 10 pre-existing reds as before (no new ones).
Boundary/ae_ci reds unchanged (E4/W1 pre-existing). Map updated.

---

## FIVE GPU VISUAL UPGRADES APPLIED (2026-11-18)

Owner supplied a complete unified implementation; applied verbatim (plus two
patch-application corrections, see below). New `src/engine3d/particles.py`
(vectorized `ParticlePool`/`DecalPool`, `pack_dots`, `pack_blood_decals`).

1. SSAO: `gl_post.PostPipeline.apply_atmos` half-res hemisphere from `f_pdepth`+
   `f_aux`, bilateral blur; emissives (`a>0.9`) exempt, rigs (`mat_id 0.75`) softened.
2. 64 tiled lights + 2 spot-shadow maps: `GLRenderer._upload_lights` packs a
   `(64,4)` RGBA32F data texture + 12x8 CPU tile bitmask; `_spot_pass` renders up
   to two 512x512 PCF perspective maps. `light_cap` default 64, software cap 64.
3. HDR GPU unification: M2/M3/M4/Walk3D -> `hdr=True`+`flush_to`; M6 2.5D ported
   to GPU extra textures (`u_extra0..2`), GPU `grade3d`+`char_lift`, no CPU
   `_decode`/`_light` on GL; software paths intact everywhere.
4. Wet reflections + exponential height fog: `textures.reflectivity()` -> `f_aux.a`
   material tag; `_ATMOS_FRAG` does SSR raymarch, 64-light specular, puddles, fog.
   M8 Mansion sets `marble_refl`.
5. Instanced particles/decals: `gl_sprites.ParticlePass`/`DecalPass` with hardware
   instancing + `u_pdepth` fade; software fallback via `_emit_fallback_fx`. Adopters:
   `topdown3d.dots`, M1-M5 blood, M6 yard, M7 raid, M8 trap/mansion.

Two corrections during application: (a) the `_SSAO_FRAG` block had to be inserted
BEFORE `_FINAL_FRAG` (inserting after its opening `"""` corrupted the shader);
(b) `release()`'s `self._drop_atmos()` initially landed in `_ensure_bloom` because
`self._drop_bloom()` is not a unique anchor — that released the bound HDR atlas
texture mid-`_run_bloom` and crashed M8 (`InvalidObject.use`); moved to `release()`.

Gates: `compileall`, `ae_normalize --changed --apply`, `ae_api_snapshot check`
(89/622 +0), `sync_arch_map --check`, `engine3d_check` (worst 4.14%, GL 17.4 ms),
`unittest` 3 shader/texture/render3d modules 13/13, `smoke_test --only m1..m8`
**SMOKE TEST: OK**, all six `m{1..6}_td3d_shots.py` wrote frames, `ae_bench_scenes all`
90f OK (trap 5.2/chase 10.5/raid 5.7/yard 13.9/train 11.3 ms). The earlier pink
Print Works fix still holds (probe 0% magenta). `ae_ci --quick` still FAIL on the
same pre-existing reds (E4/W1 boundaries, D4/D6, stale bake, 10 unit reds: m5
Channel.id, m8 font/chase/trap, raw-loads, face-exposure 173, ai_bundle pytest)
and `smoke --fast` only the two `fade_out_music` harness fakes. Map updated.

---

## PINK PRINT WORKS FIXED (2026-11-17) — GL bloom chain read uninitialised texture

The bug isolated below is fixed in `src/engine3d/gl_post.py::_run_bloom`. Root cause:
the multi-level blur loop sampled the current level's `ta` (the vertical-blur WRITE
target, unwritten on the first frame) as the horizontal-blur source instead of the
previous level's result (`src_tex`, assigned but never used). Level 0 was fine only
because `ta == src_tex` there; level 1+ read garbage f2 texture memory. With
cutscenes off that memory is zeroed (frame clean); after a 614x345 m5x cutscene it
holds magenta frame data, so the `bloom`/`grade3d` final pass floods Print Works
pink. Quarter never showed it because `flush_to` forces `bloom=0.0` when CPU items
exist, so `_run_bloom` never ran there. Fix: `src_tex.use(location=0)` in the
horizontal blur, so all bloom textures are written before being read.
- Repro probe (`Temp/opencode/pink_leak_probe2.py`) for BOTH triggering cutscenes
  (`m5x_faces_wide`, `m5x_pw_arrival_wide`): print magenta 62.83% -> 0.00%, mean RGB
  (108.7, 35.5, 94.8) -> (33.9, 30.0, 26.1), matching the cutscene-off baseline
  (34.9, 30.9, 26.7). Visual check of the fixed frame: normal warm-lit print works.
- Gates: `compileall -q src` OK, `ae_normalize --changed` OK, `engine3d_check.py`
  worst diff 4.14% OK, `sync_arch_map.py --check` OK. `smoke_test.py --fast` still
  RED only on the two known pre-existing harness fakes (`mission5_shadow_finale`,
  `mission4_cinematic_arrest`: `SimpleNamespace` has no `fade_out_music`); all other
  M5/mission checks green. `docs/ARCHITECTURE_MAP.md` updated (GPU bloom-chain
  bullet + regenerated inventory) and buglog gained `bug-gl-bloom-uninitialized-level-20261117`.

---

## PINK PRINT WORKS REPRODUCED HEADLESS (2026-11-17) — root cause isolated

Built `C:/Users/BIRIBEL/AppData/Local/Temp/opencode/pink_leak_probe2.py`:
in ONE process, render M5 Lower Quarter (quarter checkpoint, (6,6)), then
`m5mid3d.draw_m5x(scene, surf, 1500)`, then render quarter again and Print Works
(checkpoint, (5,15)); captures each frame to PNG. `ACARISTAN_CUTSCENE3D` is set
from argv. `pink_check.py` measures channel means + magenta-pixel %.
- cut3d=1 (`m5x_faces_wide` OR `m5x_pw_arrival_wide`): quarter before AND after
  cutscene normal (mean 10.6/17.1/32.5, 0% magenta); Print Works AFTER is PINK
  (mean ~107/35/94, **62.8% magenta**) — deterministic, repeated twice.
  Visual matches the owner's input_file_12.png exactly (HUD normal, world
  flooded magenta/orange/blue).
- cut3d=0, identical sequence: quarter normal, Print Works NORMAL
  (mean 34.9/30.9/26.7, 0% magenta).
- A shorter print->cutscene->print probe (no quarter render) stayed clean in
  BOTH modes, so the trigger needs the quarter render BEFORE the cutscene.
=> Answers the owner's two questions: with 3D cutscenes off Print Works is
normal; with them on the quarter stays normal after Kovac & Sandu and pink only
appears inside Print Works. Confirms hypothesis (1): a 3D m5x cutscene
(614x345 renderer on shared `engine3d.gl._CTX`) leaves GL state that corrupts
the later 1000x700 Print Works `flush_to`/post pipeline. Owner will write the
exact fix. The probe scripts are in Temp/opencode, not the repo.

---

## Print Works wide-angle left background closed (2026-11-17, uncommitted)

Applied the clean diff to `_street_set` in `src/cutscenes/m5mid3d.py`:
avenue asphalt -64..32 (z -18..8), lane dashes/tram rails to x=-58, sidewalks
-64..32, opposite sidewalk widened and centred at -16, three streetlamps down
the left avenue (-13.2/-26.5/-40), Quarter blocks out to -58 plus a far-left
skyline block, an extra opposite-side block at -24, and three emissive
lettering bars on the red blade sign; `_faces_set` cross-street end-caps at x=±22 (608/609). Verified: `ae_normalize --changed` OK,
`compileall` OK, `smoke_test.py --only m5` OK but matches ZERO checks (use
`--only mission5`: all M5 checks green except the known pre-existing
`mission5_shadow_finale` `fade_out_music` red). Re-rendered `_arrival_wide`
Angle 1 at t=200/1500/2900 (`tools/shot_m5x.py`) — left edge filled with
buildings/ground, no void. `docs/ARCHITECTURE_MAP.md` §4.3 updated + regenerated.
Pink: `--dev-m5-printworks` is a typo (`--dev-mission5-printworks`) and both dev
flags are interactive, so isolated GL/software frames were used and stayed clean.
The full quarter -> cutscene -> printworks sequence DOES reproduce (see section
above); code inspection shows glow -> `gl_post._gb_fbo` (RGBA16F `dtype="f2"`,
additive blend, sampled as `u_gbloom` and added to `col`), cone -> `_lm_tex`
(RGBA8).
`python tools/ai_bundle.py src/cutscenes/m6fx3d.py` ran: 625 lines, 1 file,
copied to clipboard.

---

## M5 mid-cutscene texture / empty-void fix + pink diagnostic (2026-11-17, uncommitted)

Owner's patch applied to `cutscenes/ps2mat.py` and `cutscenes/m5mid3d.py`.
`_class` now classifies dark, low-saturation cool colours as `"asphalt"` ->
`pavement`/`concrete`, so cool-dark asphalt and dark steel stop rendering flat.
`m5mid3d` gains cached tinted `_qt` + `_pave_tex`/`_conc_tex`, `_framed_window`,
`_quarter_block`, `_mag_van_3d`, `_paper_bales_3d`; `_street_set`, `_pw_interior`
and the rebuilt `_faces_set(r, t)` enclose the East Checkpoint / Print Works
avenue with textured pavement, kerbs, tram rails, barriers, flanking Quarter
blocks and Print Works down the cross-street. `docs/ARCHITECTURE_MAP.md` updated
(§4.3 bullet + generated rows) and `sync_arch_map --check` OK.
- The two touched files were CRLF in the repo; `ae_normalize --changed --apply`
  normalised them (now dry-run clean). Other gates: `compileall` OK,
  `smoke_test.py --only m5` OK (note: `--only m5` matches ZERO checks — use
  `--only mission5`); `--only mission5` green except the known pre-existing
  `mission5_shadow_finale` `fade_out_music` harness failure. `shot_m5x.py`
  rendered `m5x_faces_wide`, `m5x_pw_arrival_wide`, `m5x_pw_arrival_door` —
  all three visually textured with no empty void.
- **Pink Print Works diagnostic:** the supplied `--dev-m5-printworks` is a typo
  (real flag `--dev-mission5-printworks`), and both dev flags are interactive
  with no auto-exit, so I used the headless shot tools that jump to the same
  checkpoints instead. `tools/m1_td3d_shots.py` (GL) and `tools/m5_td3d_shots.py
  print` with `ACARISTAN_RENDERER=gl` AND `=software` (GL available: RX 7800
  XT): all frames normal, mean R>G>B in Print Works and cool B>G>R in M1/quarter,
  0% magenta pixels. Pink does NOT reproduce in isolated headless frames on
  either backend -> likely interactive/cached-renderer state; owner's in-game
  reproduction still needed. No baselines re-recorded.

---

## Unified world-space 2.5D rain rollout (2026-11-17, uncommitted)

Owner's spec applied: new `src/game/rain3d.py` (387 lines) plus wiring in
`walk3d`, `walking_sim`, `m1/{draw3d,draw}`, `m4/{draw3d,draw}`, `m5/draw3d`.
Three hashed world-cell depth bands (`emit`), light-reactive streaks from
`_pack_lights`/`_lit_at` (lamps, fires, headlights, torch, M5 searchlight),
ground ripples/splash crowns/puddle double-rings, sightline/roof/ground
occlusion callbacks, GL batching via `add_lines3d` and software `add_line3d`
fallback. `step_rain_drops` keeps 2D replay RNG parity; M1 drop-off films skip
their 2D rain when a 3D take drew. `docs/ARCHITECTURE_MAP.md` updated by hand
(§538/§1243) + `sync_arch_map.py` (inventory row §1549).
- **Deviation from the supplied patch (required):** the spec queued pre-projected
  2D screen tuples into `GLRenderer.add_lines3d`, which takes WORLD-space
  endpoints. That raised `IndexError: tuple index out of range` in
  `core.to_cam`, was swallowed by `walk3d.draw`'s handler, and silently
  disabled 2.5D. `rain3d.py` now keeps `proj()` only for near/off-screen
  culling and queues world endpoints (taper split interpolated in world space).
  Spotted via the caught traceback in `--only m1,m4,m5,walk`, not the exit code.
- Gates: `compileall`, `ae_api_snapshot check` (89/622 +0), `ae_import_check`,
  `ae_normalize --changed`, `sync_arch_map --check` equivalent, targeted smoke
  (`--only m1,m4,m5,walk`, no traceback) and all four td3d shot tools clean;
  eyeballed `shots/m1_td3d/m1_street_3d.png` + `shots/m5_td3d/m5_q_a_3d.png`
  (streaks visible). Pre-existing reds unchanged: `check_boundaries` E4/W1 88,
  `ae_global_names` `oil_rig_3d.py: i`. No baselines re-recorded.

---

## Verification re-run: tactical HUD / night-grade rollout (2026-11-17)

Re-checked the ALREADY-APPLIED "Shared 2.5D tactical HUD + night-grade pass"
against the owner's full spec: all 13 file changes are present. The two apparent
`grade3d.py` mismatches are later drift, not gaps — `_cones = OrderedDict()`
(LRU) and `kind="pool"` in the glow branch came from the fire/perf passes, which
also added the `"fire"` light kind. `docs/ARCHITECTURE_MAP.md` already documents
it (§531/§544/§1869); no map edit was needed.
Green: `compileall`, `ae_api_snapshot check` (89 mod/622 names), `ae_text_check`,
`ae_bench --check-budget`, `ae_normalize --changed`, all seven
`m{1..6}/walk_td3d_shots` tools wrote their stills, and every smoke check but two.
Four reds, all pre-existing / from later passes, NOT this rollout:
`check_boundaries` E4 `ui.credits` + W1 88>51; `test_m6_campaign` face exposure
173>170; `smoke_test.py --fast` `mission5_shadow_finale` and
`mission4_cinematic_arrest` — both `AttributeError: 'types.SimpleNamespace' has
no attribute 'fade_out_music'` at `app.py:2892`, introduced when the OST pass
added "fade on exit" but left the fake `audio` namespace in `smoke_test.py:9664`
(and `m5_shadow_check.py`) unpatched. Owner decision pending: fix those harness
fakes or leave them. No baselines re-recorded.

---

## HDR scoping + GPU sky fixes (2026-11-16, uncommitted)

Owner's probe pinned two root causes; both fixed:
1. HDR leaked from cached `m6world3d.rend()` renderers into M2/M3/M4/M6/walk3d/
   arena 2.5D hosts, corrupting `K_TOP..K_PTOP` key colours so M6 `_decode()`
   never swapped in wall/roof/container textures. `rend(w,h,hdr=True)` now
   scopes HDR per call; M1/M5 request True, others False, all save/restore.
   M6 also forces `dither=False`/`ps1_snap=False` and restores them.
2. GPU skies need `buf is r.surface`: M7 stage passes `r.surface`, M8 chase
   dawn uses `night_sky(gpu=False)` + `stratus`, `night_sky` clears stale sky
   with `set_sky(None)`. Added GPU `_gl_spec` to blob shadows (avoids double
   readback) and fixed M6 reticle alpha via RGBA_MULT.
- Gates: `compileall` OK, `ae_normalize` OK, `test_gl_composite` 6/6 OK,
  `engine3d_check` parity 4.14% OK (software 15.4 / GL 9.2 ms), GL smoke
  `m1..m8` **SMOKE TEST: OK**. In-game visual checks of M6 2.5D textures and
  M7 raid/film skies are the owner's.
- `docs/ARCHITECTURE_MAP.md` updated.

---

## GPU Phase 1: HDR/MRT + GPU sky/sprites/post (2026-11-16, in progress)

Applied verbatim: new `engine3d/gl_sprites.py` + `gl_post.py`; GLRenderer gets
RGBA16F colour + `f_aux` + `f_pdepth` MRT FBO, `flush_to`/`present_to`,
`_render_into_fbo` and single-readback post; `core.py` set_sky stub; `_gl_spec`/
`_gl_surf`/`_gl_lines` on m5fx3d/m6fx3d/fire3d/topdown3d; GPU sky hooks in
m6world3d/m7world3d; `post3d.gpu_spec`; GL wiring in M1/M5 2.5D, M6 train/yard,
M7 raid, M8 set/chase/mansion.
- Fixed two regressions from this pass: `ctx.depth_func="always"` raised
  SystemError in this moderngl build, which tripped `td.disable()` 5x and left
  dev-skips stuck in 2D for the session — depth clear now uses `"<="`. Also
  `m6world3d.night()` needed `gpu=` passthrough, and gl_sprites halo path had
  to tolerate specs without `radius_m` (rx_m-only). Fresh game launch restores
  2.5D.
- Gates: `ae_normalize` OK, `compileall` OK, unit discover 601 tests (4F/6E —
  all pre-existing), `ae_engine3d_parity` OK, `ae_bench3d --check-budget` OK.
- **Resolved:** owner found the real root cause — `clear_depth()` used
  `depth_func="<="` with a quad at 1.0, so against a fresh depth texture of
  0.0 nothing passed and 100% of geometry was culled (only sky survived).
  Now probes `depth_func="1"` at init with `">="` fallback, and every MRT
  sky/bg/post pass explicitly resets color/depth masks. Also fixed
  `ctx.NEAREST` -> `self.ctx.NEAREST` in resize and `_split_items` handling of
  `lines` items. `engine3d_check.py` parity back to 4.14% OK (software 12.6 /
  GL 7.8 ms); GL smoke `m1,m6,m7,m8` all OK including train viewmodel/scope.
  `check_boundaries` W1 now 88 (pre-existing gate; new engine3d -> missions.m1
  grade3d import in `gl_post._render_grade3d`).
- `docs/ARCHITECTURE_MAP.md` updated.

---

## More benchmarks (2026-11-17)

Added `tools/ae_bench_scenes.py` (diagnostic, not a CI gate): times
update+draw on nine more 3D scenes — M8 trap/chase/kill/mansion/flight/ridge,
M7 raid, M6 yard/train — with `--frames`, `--runs`, `--backend`, reporting
avg/p50/p99/max ms and fps. `docs/ARCHITECTURE_MAP.md` §21/§18 updated.
Sample (GL, 40 frames): trap 163 fps, chase 77.5, kill 191, mansion 144,
flight 126, ridge 185, raid 132, yard 69, train 73 — yard/train/chase are the
slowest of this set. `compileall`/`ae_normalize` clean.

---

## FPS baseline for the pending big performance upgrade (2026-11-16)

Owner is planning a large perf upgrade; these are the reference numbers to
compare against. Clean serial runs (FPS = 1000/frame-ms). "Before" = pass-1
serial runs under residual parallel-load contention, so ratios are inflated —
trust the absolute "after" numbers. NOTE: measured after Pass 2, **before** the
fire3d overhaul (only `engine3d_check` re-ran after that: software 40.3 ms /
GL 13.9 ms; no FPS probes re-run).

| Probe | Before | After (pass 2) |
|---|---|---|
| `m7_prof w2` mean | 182.70 ms / 5.5 fps | 46.92 ms / 21.3 fps |
| `m2_fire_probe --live` 3D median | 54.07 ms / 18.5 fps | 25.27 ms / 39.6 fps |
| `m2_fire_probe --2d` median | 70.15 ms / 14.3 fps | 10.31 ms / 97 fps |
| `ae_bench` m5-quarter avg | 41.77 ms / 23.9 fps | 15.13 ms / 66.1 fps |
| `ae_bench3d` office3d q2 | 87.00 ms / 11.5 fps | 16.32 ms / 61.3 fps |
| `ae_bench3d` depot3d q2 | 101.28 ms / 9.9 fps | 14.98 ms / 66.8 fps |

M6 (measured only after pass 2): train 12.62 ms / 79.2 fps, yard 10.15 ms /
98.5 fps. `ae_bench3d` q1 office/depot 16.40/6.78 ms, q0 15.08/4.26 ms.
Still under 60 fps after pass 2: M7 w2 (~21 fps) and M2 3D fireball (~40 fps) —
likely targets for the upgrade.

---

## Fire overhaul: volumetric fire3d + un-crushed lightmap (2026-11-16, uncommitted)

Owner's visual pass, applied across 14 files + new `src/cutscenes/fire3d.py`
(886 lines). Replaces stacked cardboard flame cutouts / hexagon smoke / oil-rig
emissive cubes with one deterministic turbulent system: 24-frame seamless
advected-turbulence flame atlas (feathered SRCALPHA body + additive core),
warm-underlit soft smoke, feathered ember beds and rising embers. `GLRenderer`
now honours `phys_occ` for per-pixel physical-depth occlusion of fire/smoke
(no light-anchor single-point kill). `grade3d.apply` handles a new `"fire"`
light kind (amber spill + cream core + bloom) so the night multiply no longer
crushes fire; M6 bakes warm fire spill into `_light` directly; M4/M5 car/tram
flashes emit `fire` lights. M7/M8 tank fires use `layer=2` so actors sort in
front on software. No gameplay rules changed.
- Gates: `ae_normalize --changed --apply` OK, `compileall -q src` OK,
  `test_gl_composite`/`test_weather3d` 10/10 OK, `test_oilrig_collapse` 11/11
  OK, `ae_engine3d_parity` OK, `smoke_test.py --only m1..m8` **SMOKE TEST: OK**.
- Visual captures all wrote frames: `m1_td3d_shots`, `m2_td3d_shots`,
  `m5_td3d_shots`, `render_m7_feedback` (9 previews + 2 sheets),
  `oilrig_preview` (13 frames in `tools/out/oilrig/`). In-game eyeballing of
  barn/tank, truck/blast, molotovs/burning tram is the owner's:
  `--dev-mission7-raid`, `--dev-mission7-finale`, `--dev-mission8-trap`,
  `--dev-m1-game`, `--dev-mission2-truck`, `--dev-mission5-game`.
  `docs/ARCHITECTURE_MAP.md` updated.

---

## Pass 2 perf: mesh collider + remaining draw3d/train (2026-11-16, uncommitted)

Owner's final perf pass applied verbatim to 4 files. `engine/collision/mesh.py`
gains precomputed triangle edges/Y bounds, a local 3D AABB ray clip, Y-band
triangle culling and a no-`set()` single-cell path; `m1/draw3d` evicts the
oldest 128 entries of its three fire/pool caches instead of wiping them;
`m3/draw3d._draw_fx` culls off-screen fire zones; `m6/train3d` caches the fade
veil and reuses `add_humanoid` joints for dead guards (one `pose_world()`
instead of two). No gameplay rules changed.
- Gates: `compileall -q src tools` OK, `ae_normalize --changed` OK,
  `ae_api_snapshot check` OK (622 names), targeted units incl.
  `test_engine_collision_mesh` **68/68 OK**,
  `smoke_test.py --only m6,m7,m8,m2,m5,engine3d` **SMOKE TEST: OK**.
  `check_boundaries.py` / `ae_ci.py --quick` unchanged pre-existing reds.
- Serial probes (clean, no parallel contention):
  `m7_prof w2` mean 46.92 ms p99 91.46 (was 182.70 in the pass-1 serial run),
  `m2_fire_probe --live` median 25.27 ms p95 30.82 (was 54.07),
  `--2d --live` median 10.31 ms p95 13.86 (was 70.15),
  `m6_phases train` 12.62 ms/frame (79.2 fps; `_draw_guards` 0.01 ms),
  `yard` 10.15 ms/frame (98.5 fps),
  `ae_bench` 15.13 ms p99 27.51 (was 41.77),
  `ae_bench3d` office3d 16.32 / depot3d 14.98 ms q2 (was 87.00/101.28).
  Caveat: earlier runs were under parallel-load contention, so the deltas
  overstate the pure pass-2 gain; absolute numbers are the trusted ones.
  `docs/ARCHITECTURE_MAP.md` updated.

---

## Pass 1 perf: gas drums / fire / shared hot paths (2026-11-16, uncommitted)

Owner's perf rollout applied verbatim across 13 files (GL composite scratch
buffers + `draw_depth` per-point spark occlusion + conditional depth readback +
bone buffer reuse; software blob LRU + inlined normals; `pose_world` radius
pruning; m7world3d cached/packed flame templates + smoke-base separation;
m6fx3d/m5fx3d bounded LRU + pre-sliced Bayer + cached stars; m7 gas-drum
smoke/glow reductions; FireZone surface caches; LightBuffer LRU + reused
upscale buffers; topdown3d/grade3d LRU; m6world3d flake bounds; m2 blast halo
clamp). No gameplay rules changed. Two CRLF files normalised via
`ae_normalize --changed --apply`.
- Gates: `compileall -q src tools` OK, `ae_normalize --changed` OK,
  targeted units `test_gl_composite/test_m7_campaign/test_engine_render2d/
  test_weather3d` **58/58 OK**, `smoke_test.py --only m7,m2,m5,m6`
  **SMOKE TEST: OK**. `check_boundaries.py` and `ae_ci.py --quick` still show
  the same pre-existing reds (E4 credits, W1 87>51, D4/D6, stale bake, 10
  unit reds).
- Serial probes (parallel runs inflate timings; these are standalone):
  `m7_prof.py w2 --time` mean 182.70 ms p50 217.11 p99 564.53 (600f);
  `m2_fire_probe.py --live` 3D median 54.07 ms p95 160.55 (120f, 23 zones);
  `m2_fire_probe.py --2d --live` median 70.15 ms p95 152.03;
  `ae_bench.py` m5-quarter avg 41.77 ms p99 137.10;
  `ae_bench3d.py` office3d 87.00 / depot3d 101.28 ms (software q2).
  Owner to judge whether these scenes still feel heavy; Pass 2 targets
  m1/draw3d `_fire`/`_draw_walls`, m3–m6/draw3d, m6/train3d, m8 3D scenes.
  `docs/ARCHITECTURE_MAP.md` updated.

---

## Track 20 + M7 shift-at-the-shotgun (2026-11-16, uncommitted)

New `20_dust_on_the_road.mp3` (Track 20, 7/4 G minor, 92.4s / -1.2 dBFS,
rendered by `python tools/build_ost.py 20`). `tools/ost/album.py` is now a
20-track album. M7 wiring: `m7_audio.MUSIC["prep"]` = 20; `m7/flow.STAGE_MUSIC`
`STAGE_PREP` "farm" -> "prep"; `m7/flow.film_music` switches to "prep" the
moment `current_shot()["scene"]` is `m7_runner_shotgun` or `m7_runner_gun`,
so the uneasy ticking starts as Alex hands over the shotgun and carries into
prep; chores stay on 16, raid-in/raid stay on 09. No other mission/state files
touched.
- Gates: `compileall -q src tools` OK, `ae_normalize --changed` OK,
  `python -m unittest tests/unit/test_m7_campaign.py` 29/29 OK,
  `smoke_test.py --only m7` **SMOKE TEST: OK**. `docs/ARCHITECTURE_MAP.md`
  updated; no baselines re-recorded.

---

## 19-track OST rollout (2026-11-16, uncommitted)

Seven new tracks in `tools/ost/album.py` (13 Wet Concrete, 14 After Hours,
15 Cold Iron, 16 Mending Wire, 17 Cold Marble, 18 To the Crossing,
19 Paper Trail), rendered by `python tools/build_ost.py 13 14 15 16 17 18 19`
into `assets/music/ost/` + `build/ost/` (all peaks -0.9..-2.6 dBFS). Wired
through `core/score.py` (mission-keyed `CALM`/`TENSE` dicts + `TENSE_DEFAULT`,
`is_tense` fade flag), `m7_audio`/`m7.flow` (farm=16, finale=19),
`m8_audio`/`m8.flow` (approach/mansion=17, trap=13, chase=18, flight=10), and
`app.py` (M6 film cues 15/07/19, BRIEFING + MISSION_COMPLETE play 19 and fade
on exit, `_keep_music_for_credits` preserves M8's title theme into CREDITS).
No gameplay rules, maps or dialogue touched.
- Gates: `compileall -q src tools` OK, `ae_normalize --changed` OK,
  `m5_finale_cut_check.py` OK, `smoke_test.py --only m6,m7,m8` **SMOKE TEST: OK**.
- `ae_ci.py --quick` still **FAIL** with the same pre-existing reds documented
  below (boundary E4/W1 87>51, D4/D6 greps, stale asset bake, 10 unit reds:
  m5 finale audio, m6 exposure 173>170, raw-loads, m8 chase/trap,
  ai_bundle_app) — none OST-related. `docs/ARCHITECTURE_MAP.md` updated.
- Rebuilt 13-19 from scratch (same session): nine new voices in `tools/ost/synth.py` (`cello`, `vibra`, `analog_lead`, `upright_bass`, `sub_kick`, `ind_snare`, `brush`, `shaker`, `clave`) and a clean replacement of the t13-t19 block in `album.py` — new meters (5/4, slow 4/4 noir, 6/8, 3/4, 4/4 march, 4/4 motorik, 4/4 chamber), no reused grooves/bass/progressions/motifs from 01-12. Filenames unchanged, so score/app/m7/m8 wiring stayed as-is. Re-rendered peaks/durations match the owner's verified values exactly (106.7s/-1.2, 118.9s/-1.9, 107.9s/-1.2, 89.7s/-2.3, 104.0s/-1.6, 86.1s/-0.8, 102.0s/-2.6). All gates re-run green where they were green before; `ae_ci.py --quick` reds unchanged (pre-existing).
- Owner still needs to listen to the cues in-game; no audio baselines exist.

---

## Shared 2.5D tactical HUD + night-grade pass (2026-11-16, uncommitted)

Owner's rollout across the shared grading/rim kit, shared HUD, walk3d, M1-M6
and MP Arena, applied verbatim. No gameplay rules, maps, dialogue or saves touched.
- **New `src/ui/tactical_hud.py`**: single source of truth for M1-M6
  `HUD_MARGIN=18`, `PANEL_GAP=6`, `TACTICAL_THEME`, `draw_tactical_corners`,
  `tactical_panel_bg`, `place_minimap`. `engine/ui/theme.py::Theme.panel()` now
  draws 2px brackets + top catchlight only when `extra["tactical_hud"]` (cache
  key includes the flag; default themes unchanged). `m6/hud_ui.py` re-exports
  the shared theme/panel helpers instead of owning copies.
- **Shared grade/rim** (`missions/m1/grade3d.py`, `game/topdown3d.py`): the
  grade now has native `.convert()` gradients, a bloomed "glow" radial, a
  rippled "reflect" streak and a 64-angle cached directional "cone" flashlight
  (6-tuple light). `td.add_player_rim` is the shared cool-rim + optional GL
  spot helper; M1-M5, walk3d and arena now route the player fill through it.
- **Night contrast/refs**: deeper blue-slate AMBIENT + darker wall caps, wet
  reflections, 2-layer grounded contact shadows, warmer sodium lamps in
  walk3d; M1/M2/M4 flashlight cones; M3 slate-teal (no prisoner torch); M5
  per-stage contrast + torch only in quarter/print/tunnel; arena ambient tone
  down so sconce pools pop. M6 puddle sheen extended to noman/rail aprons.
- **Layout**: all M1-M5 gameplay HUDs now pass `TACTICAL_THEME` to the shared
  `engine.ui.std` widgets, use `tactical_panel_bg` and 18px/6px margins, and
  call `place_minimap`. M4 siege/supply plates and M3 checklist use the same kit.
- Gates: `compileall -q src` OK, `ae_api_snapshot check` OK (89 modules/622
  names), `ae_text_check` OK, `ae_normalize --changed` OK, `ae_bench --check-budget`
  OK, full `smoke_test.py` **SMOKE TEST: OK**, all seven `m{1..6}/walk_td3d_shots.py`
  tools wrote their stills, `docs/ARCHITECTURE_MAP.md` updated.
- Pre-existing reds (not from this pass, in this dirty tree):
  `check_boundaries.py` E4 `ui.credits` + W1 87>51 (untouched files), and
  `test_m6_campaign` face-exposure 173>170 (cutscene-only; this pass touched
  gameplay `draw3d`, which `m6films` does not import). No baselines re-recorded.
- Owner still needs to eyeball the new grading/HUD in-game and decide whether
  to refresh `tests/golden/baseline_v0` (expected HUD/lighting diffs).

---

## M8 Duty route playable end to end (2026-11-15, uncommitted)

Mansion rebuilt (second pass): `duty/mansion3d.py` + `mansion_set.py` follow
the Revenge funeral estate. Five areas (gates, grand hall, gallery, study,
helipad terrace), checkpoints 0-4 (`--m8-cp=`), rifle + shotgun (suppressed
pistol removed), car explosions, falling chandeliers, heli liftoff under fire.
Interior uses flat colours; floors that sit on box tops must be layer 2 or the
box needs `skip=("top",)` (GL layers paint by slice, not depth). Liftoff films
reframed (camera stays on the terrace). Flight lawn moved to z 12, r 48.

Duty ladder approach -> mansion -> liftoff -> flight -> crash -> ridge ->
d_epilogue now runs to the outro. New: `missions/m8/duty/flight3d.py`
(door-gunner chase, 5 sections, `STATE.m8_flight_cp`), `duty/ridge3d.py`
(scope finale: zoom, sway, SHIFT breath, wind+drop, rescue timer retry),
crash + inauguration films in `cutscenes/m8dutyfilms.py`, timelines
`m8.d_crash` / `m8.d_epilogue`, VO_430-455 caption rows, beds `flight`/`ridge`.
Fixed mansion first-draw `KeyError: 'truck'` (draw fallback skipped the stage).
Gate `mission8_duty` OK; full smoke OK. Not played by hand yet: flight
difficulty/timing and ridge feel are untuned.

## Mission-complete case dossier (2026-11-15, uncommitted)

Replaced the legacy floating MISSION_COMPLETE card (and the interim CRT build)
with a physical KRAP Intelligence case file on a tungsten-lit desk. Owner's
patch applied verbatim; two owner-approved polish fixes:
- **`src/ui/mission_complete.py`** (605 lines, deliberately unlike
  `ui/mission_failed`): open manila folder with index tab + spine fasteners,
  taped 160x95 pixel-art field photograph (upscaled 2x nearest, one painter per
  mission), paperclipped audio transcript slip, cream FORM KR-47 sheet with
  bulleted outcome, dotted-leader ledger rows (`ELAPSED TIME .... 04:18`) and a
  tilted rubber stamp, plus a steel command rail (`y=624..700`).
  `PROFILES[key] -> (location, exhibit_caption, photo_kind, stamp_colour)`,
  `_DEBRIEF`, `ledger_rows` (no score/rank), `debrief_copy` (M8 splits on
  `m8_route`, stamp becomes CASE CLOSED), `button_specs` -> `[menu, continue]`.
  The whole sheet is cached on a signature and re-blitted: **one blit/frame**.
- **`src/app.py::_MissionCompleteState`**: `_has_next_mission()` +
  `_advance_campaign()` (the old chain, moved out verbatim) and thin
  `handle_event`/`render` delegating to the module; `enter()` latches
  `STATE.mission_end_time` when a mission ended without setting it, so the
  ELAPSED clock freezes instead of ticking on the debrief.
- **`src/game/content/strings/en.json`**: 17 `mc.*` keys (0 missing, 0 unused).
- **`src/ui/mission_complete_3d.py`** (663 lines): live engine3d diorama viewport
  embedded in the dossier exhibit Polaroid frame; one scene per mission using
  real meshes/textures/Humanoid rigs (krap_van, car_m2, barrel, molotov,
  pc_zarya, monitor_crt/lcd, medkit, pill_bottle, m7world3d farm, chase_set
  train/tractor, m6world3d snow/night/FX); slow camera drift, reduced_motion
  freezes, GL/software auto-select, ACA_MC_2D=1 opt-out, traceback-logged
  fallback, epoch-bumped static bake for M7. Per-cut PNGs in
  `shots/mission_complete_3d/`.
- **`tests/unit/test_mission_complete_ui.py`** (13 tests) + **`tools/preview_mission_complete.py`**
  (`MISSION COMPLETE CHECK: OK`, 9 dossier PNGs + 10 exhibit cuts, asserts the
  sheet cache is not rebuilt between frames).
- Gates: `compileall` OK, `ae_text_check.py` OK, `smoke_test.py --only
  radio,mission4,mission6,mission7,mission8` **SMOKE TEST: OK**,
  `m5_finale_cut_check.py` (MENU path) OK, `m5_shadow_check.py` OK.
- Polish fixes on top of the patch: the two footer lines are shortened by
  splitting the existing strings on ` - ` (they were ellipsized mid-word), and
  a short transcript gets ruled continuation lines instead of a blank slip.

---

## Shadow visibility pass: 2.5D + 3D (2026-11-15, uncommitted)

Owner's 4-group shadow patch, applied verbatim; nothing else touched.
- **Side-view blob collapse** (`engine3d/core.py:_blob_item`): screen
  width/height was measured by projecting world +X and +Z, so an east/west
  camera (`kill3d` 270, `raid3d` 90, yard/trap/chase scenes) collapsed every
  blob to a 4x3 px dot (or `None` near NEAR). Now the radius is projected
  along the camera's horizontal `fwd`/`right` basis (`r_side`/`r_fwd`, with
  `self.right` as the degenerate fallback) and the width uses the full 2D
  distance `hypot(ex[0]-c[0], ex[1]-c[1])`. Identical at yaw 0; measured
  51x27 px at N/E/W/S/NE on the same blob.
- **Bias sign** (`core.py:add_blob_shadow`): key is now `lay*1e6-c[2]+0.5-bias`,
  matching `add_sprite` and `GLRenderer.add_blob_shadow`; the old `+bias`
  pushed negative-bias shadows behind the floor.
- **2.5D layering** (`game/topdown3d.py`, `missions/walk3d.py`, `m1..m6/draw3d.py`,
  `ui/arena_view3d.py`): `td.cast_shadows` queued `layer=1, bias=-200.0`
  (alpha walk3d/arena 150, m1-m5 155; M6 stays 100 so `m6/draw3d._decode`
  is unchanged). Every `td.shadow`/`td.tac_ring` moved `layer=0 -> layer=1`
  with a negative bias, and `add_humanoid` now passes `shadow=(1, -0.5)`
  (M2 sniper deck `(2, -0.30)`). Dead-player shadows added in walk3d, arena,
  m1-m4 and M6.
- **3D ground layers**: `m6/train3d._shadow_for` always returns `_PLAT_SHADOW`
  (+3 actor calls); `m7/raid3d._GROUND_SHADOW = (1, -4.0)` for 6 actor calls
  + pig/dog blobs; `m8/chase3d` decks `(2, -0.30)` vs ground `(1, -4.0)` (+3
  vehicle blobs); `kill3d` catwalk `(2, -0.30)`; `trap3d._shadow_at(y)` picks
  catwalk vs ground per actor height.
- Gates: `compileall -q src` OK; `smoke_test.py --only
  m1,m2,m3,m5,m6,m7,m8,arena` **SMOKE TEST: OK**; `smoke_test.py --fast`
  **SMOKE TEST: OK**; `engine3d_check.py` worst diff 4.31% -> OK
  (software 14.3 ms / gl 6.7 ms); `tests.unit.test_cast_shadows`,
  `test_engine_core`, `test_gl_composite`, `test_m8_chase_gun` 36/36 OK;
  `ae_normalize --changed` OK.

---

## M3 Kill Order rebalance: de-meatgrinder pass (2026-11-15, uncommitted)

Owner's third patch batch, applied verbatim; all `ko_playability_audit.py`
invariants kept (`HOLDOUT_DOOR_FRAMES = 2700`, beat-gate wave IDs 0/1,
wave-3 closet flush).
- **`m3/sweep.py`**: `MAX_CONCURRENT` 9 -> 6; `ROLE_TUNING` softened
  (guard 80hp/68cd/11, breacher 100/56/13, shield 165/74/10,
  technician 75/82/9, marksman 90/100/22); `OVERWATCH_TELEGRAPH` 54 -> 78
  (1.3 s) and the marksman now fires ONE 22-dmg shot per cycle (was a 2x22
  burst) with a longer cool (`135+rnd(0,60)`); Wave 2 fires on
  "wave 1 cleared" or +1500 ticks (was a flat +900) with 4 spawns (5 before),
  Wave 3 drops one of its three line guards; holdout ring 1.6-3.2 -> 2.6-4.4
  tiles off the van, `holdout_cap = MAX_CONCURRENT` (was +2) and the pair
  cadence 200 -> 300 ticks.
- **`m3/world.py`**: 4 new `_KO_PICKUPS` on the fight route - bandages at
  (5,16), (19,25), (32,33) and a spare mag at (29,35); all on walkable floor,
  off `_KO_VAN_RECT`, all flood-reachable from the (6,3) spawn.
- **`m3/flow.py`**: KO checkpoint starts with 3 spare K-9 mags (was 2).
- Fixed a latent `NameError` in `src/tools/ko_playability_audit.py` (line 223
  used `_sweep_mod` before its import; now `sweep`), so the audit runs again.
- Gates: `compileall -q src` OK, `smoke_test.py` m3 pass **SMOKE TEST: OK**,
  m3 unit modules 22/22 OK, `ae_normalize --changed` OK, headless real-loop
  KO jump 301 frames clean. End-to-end headless KO probe: holdout commits at
  tick 197 with waves 0-3 wiped, exfil door cycle hits exactly 2700,
  stage -> `broadcast_transition` -> `broadcast`.
- Audit result: 10/14 PASS, the 4 reds are checks 3 (walk-only Router never
  reaches the van), 4 (Volkov bail starts 152 px from the stair, needs
  >=450), 7 (grand-tour jitter) and 8f (same walk failure). Proven NOT caused
  by the rebalance: re-running the audit with `MAX_CONCURRENT`/`ROLE_TUNING`/
  `OVERWATCH_TELEGRAPH`/wave rosters restored to the old values reproduces
  the identical 4 failures, and check 9 flips pass/fail between runs
  (bot/RNG flakiness). The invariants the brief names pass: 8a-8e (beat
  gates), 6 (closet flush), plus 1, 2, 5.

---

## M3 Kill Order perf pass: AI thrash + KO renderer churn (2026-11-15, uncommitted)

Owner's second patch batch, applied verbatim; no gameplay rules touched.
- **`entities/enemy_ai.py`**: `_can_see` clips against an AABB prefiltered
  subset (`collidelistall`, only when `len(walls) > 32`); `_update_pathfinding`
  returns early and bumps `path_timer` when A* yields nothing; `_move_toward`
  probes/collides against `near_walls`/`c_walls` (probe box, movement box) and
  only forces a repath on "both axes blocked" when it had a path (`had_path`),
  so a CHASE enemy parked behind a locked KO door stops re-running the full
  grid every frame. `_apply_move` uses the same movement-box prefilter.
- **`game/topdown3d.py`**: `put(..., static=True)`; dynamic props skip the
  `_cache["packed"]["placed"]` lookup/insert so spinning pickups stop wiping
  the 2048-entry static transform cache. `m3/draw3d._put` forwards `static`,
  and the spinning pickup gun / pickup mesh / Volkov mag / molotov pass
  `static=False`.
- **`m3/sweep.py`**: `draw_overwatch_laser` reuses one module-level
  `_LASER_LAY` SRCALPHA surface (cleared only inside the dirty rect, blitted
  dirty-only; beam-less frames dirty just the glint). `update_kill_order`
  hoists `_solid_walls()` out of the enemy loop, prefilters by the
  enemy->player segment bbox and breaks on the first sighting.
- **`m3/systems.py`**: `_m3_volkov_segment_clear` and
  `_m3_enemy_has_los_to_point` bbox-prefilter their wall lists;
  `_m3_volkov_build_grid` memoises on a `(len, x*, y*)` wall hash
  (`_VOLKOV_GRID_CACHE`, cleared past 8 entries) and hands out row copies;
  `_update_volkov_ally` drops `or not path` from the replan condition (no more
  full-grid rebuild every frame when the repath returns `[]`), clears
  `m3_volkov_path_goal` on `direct_clear`, and zeroes the timer when the path
  is consumed.
- **`m3/wings3d.py`** KO van: GL keeps the packed path; software bakes a
  world-space mesh once (`("van_world", vx, vz)`) and `add_dynamic`s it.
  Beacon pulse/colour quantised to eighths (`bq`) so `D._glow` stops
  rebuilding a surface every frame.
- Gates: `compileall -q src` OK, `smoke_test.py` (m3 run) **SMOKE TEST: OK**,
  `tests/unit` m3 modules 31/31 OK, `ae_normalize --changed` OK, and a
  headless `--jump m3-kill-order` loop (301 real frames, software renderer)
  exits clean. `tests/unit` full discover: 9 reds, all pre-existing/unrelated
  (m5 `Channel.id` pygame-ce mismatch, m6 exposure 173>170, assets raw-load
  scan, m8 chase/trap).

---


## AI Bundle app: paste a file request -> clipboard (2026-11-15, uncommitted)

`tools/ai_bundle_app.py` (gui) turns an AI's "share these files" message into one
paste-ready bundle: folder bullets scope bare names, `mN/`, `ui/`, `core/`
shorthands and `{1..6}` braces resolve, and >800-line files are sliced by the
names the message asks for (AST defs/classes/module constants + the enclosing
class header + the import prologue; whole file when nothing resolves, or when a
slice would cover most of it). Header format = `ai_bundle.py`'s, so they are
interchangeable. `--selftest` pins the 15-file example, `--check FILE` prints the
manifest. Built to `apps/AIBundle.exe` by the new `tools/build_apps.py ai_bundle`
(onefile/windowed, `tools/ai_bundle.ico`). Gates: selftest OK,
`compileall -q src`, `AE NORMALIZE --changed`, `smoke_test.py --fast` all OK;
`sync_arch_map.py` run (line counts of the in-flight edits above).

Bug sweep after the first build (all fixed, exe rebuilt): `./src/x.py` (and
`src\\x.py`) were dropped by the path regex lookbehind; markdown
backticks/asterisks leaked into descriptions and repeated paths appended the
description twice; a URL tail (`https://x/docs/state.py`) resolved to a project
file; "full file" in the description now disables slicing; the theme switch ran
a second Tk mainloop in the dead window (now the same restart-after-mainloop
pattern as `paste_apply.py`, with pending `after()` jobs cancelled); the
`time.time()` paste window became a `state["built_text"]` comparison, so typing
right after a paste refreshes instead of being skipped.
Known edges, accepted: a bare ambiguous name (`draw3d.py`) is reported "not
found" rather than expanded to every mission; the body-text relevance pass can
pull a few extra helpers into a slice.

---

## Weapon-swap animations: 2.5D campaign/MP + 3D trap (2026-11-15, uncommitted)

Owner's focused diff applied verbatim across four files; no gameplay rules,
maps, dialogue or saves touched.
- **2.5D shared** (`src/game/topdown3d.py`): `_SWAP_TUCK` +
  `apply_swap_pose(pose, k)` ease the arms/gun down to a hip/sling tuck
  (wrap-safe, spine/head follow). Campaign draws route through
  `m1.draw3d._body`, which now derives the swap from `STATE.weapon_swap_timer`
  for the `"player"` key only (melee wins), forces `ready` and applies the
  tuck; flash kick is suppressed during the swap. `_Meta3D` in
  `ui/arena_view3d.py` tracks `rig`/`from_rig` and decrements the networked
  `v.swap_timer`, drawing the old rig until the midpoint.
- **3D trap** (`src/missions/m8/revenge/trap3d.py`): `SWAP_S = 0.44`,
  `_swap_pose()` (bladed Fallow/OS-12 ready hold -> tuck), `_switch_weapon`
  keeps `self.weapon`/`MAG`/`mag` immediate but renders `_swap_from` for the
  first half, flips the mesh at `swap_u >= 0.5` with a `rifle_handle` cue,
  eases `SG_BLADE_YAW` so the hips never snap, and gates `_fire`,
  `_begin_reload` and ADS. Climb uses `instant=True`.
- Gates: `compileall -q src` OK, `AE NORMALIZE --changed` OK,
  `smoke_test.py --only m2,m3,m5,m8,arena` and full `--fast` both
  **SMOKE TEST: OK**; `test_m8_trap_mechanics` swap test passes (the other
  2 reds - missing `smokes` attribute, truck crash - reproduce at HEAD,
  proven by reverting `trap3d.py`). Headless probes drove both trap swap
  directions (40 draw frames each) and the 2.5D `_body` swap with no faults.
  Owner playtest still wanted: `--dev-mission2-game` (Q), arena, and
  `--dev-mission8-trap` (Q/1/2/wheel).

---

## M1 Volkov standoff: pacing, framing, the run, the captions (2026-11-15, uncommitted)

Owner's four complaints (frozen pacing/spotter, flat camera with a snap on escape,
half-speed run that popped out of a closed shutter, 24 px legacy subtitle bar) are
fixed in `m1/update.py`, `m1/draw.py`, `m1/draw3d.py`, `core/interactions.py`
(+ `tools/smoke_test.py` expectations).
- **Root cause of the freeze**: `_standoff_update()` returns True (frame frozen), and
  the whole escape block lived below that early return in `game_update`, so the run
  never advanced during the standoff. It is now `_update_volkov_escape()`, driven from
  the standoff's own `escape` phase AND from `game_update` (after `Door.update`) for
  the loud route. Do not put per-frame world work below that early return (buglog
  bug-332).
- **Phases**: `talk` (speechbox `Pacer` + `reveal_window` timing, Volkov backpedals
  toward the bay on beat 3+) -> `spot` (28 frames, K nudged into the row-25 gate
  doorway so the red '!' lands on a visible body; camera frames all three) ->
  `escape` (latch the alarm, hold `_STANDOFF_ESCAPE_FRAMES = 56` on the sprint,
  `bar_k` fades the letterbox).
- **The run**: `volkov_escape_timer` 90 -> 210; shutter lifts to 0.58, he ducks under
  it (2D body squashed + `pose_run` blended 42% into `POSES["crouch"]` in 2.5D), it
  slams behind him, then he runs east along row 30 to `(26*64+48, 30*64+36)`. Draw
  uses `_m1_volkov_angle` (no per-frame re-aim at the old tile centre).
- **Captions**: `LETTER_H` bars via `bar_k` and `ui.speechbox.draw_caption` (bitmap
  font), replacing the hand-rolled 24 px strip; `STANDOFF_BAR_H` deleted.
- **2.5D camera**: `_standoff_cam()` eases `cam_blend` (pitch -13, dist -7.5, fov -4,
  look_h +0.45; 0.55x in the escape) with a snap guard for teleports; the bay shutter
  cutaway is suppressed while the standoff/escape runs so the door reads.
- Gates: compileall, `ae_dialogue_check`, `ae_text_check`, `smoke_test.py --only m1`,
  full `--fast` smoke (OK), `ae_normalize --changed`, `m1_td3d_shots.py` all pass;
  2D + 2.5D probe frames looked at (talk/spot/escape, doors end at 0.0, final pos
  ~(1704, 1956)). **Not** hand-playtested: `python acaristan.py --dev-m1-game` and
  `set ACA_TD_2D=1` are the owner's.
- Pre-existing reds (proved by stashing this work, NOT caused by it):
  `tools/check_boundaries.py` (E4 `ui.credits` + W1 76 > 51 from untracked files) and
  `tools/ae_replay.py check --only m1` (dirty-tree content drift). No baselines were
  re-recorded.

---

## M6 rail lag and K-9 supply (2026-11-15, uncommitted follow-up)

The three top-down stages and train share the K-9 supply; the authored maps had
no ammo pickups. The committed supply ladder (`9d03fae`) now starts with four
spares, drops a mag every second Guard kill (six-spare cap), floors spares at
no-man's-land/rail/train entry, and gives the separate yard 150 reserve and a
2.4 m body-loot radius. `tools/m6_ammo_check.py` passes.

The rail 2.5D GL path still cost 54–71 ms **draw-only** (six Guards, ten corpses)
despite culling/decode work (`17618b1`). `m6/draw.py` now gates rail to its
existing 2D painter by default (9–10 ms in the same probe), including the 2D
aim ray; `ACA_M6_RAIL_25D=1` opts back into 2.5D. Customs/no-man's-land and
the dedicated train/yard scenes are unchanged. `m6/draw3d.py` also caches
settled corpse geometry on software only for the opt-in path (pixel parity in
two views). Gates: ammo check, targeted M6 smoke, full `--fast` smoke,
compileall and AE NORMALIZE --changed OK. M6 unit suite passed 57 earlier,
but the current shared-film worktree now fails an unrelated
`test_face_exposure_is_readable_on_software_frames` (insert-ground mean 173 >
170; deterministic rerun). The rail gate regression itself passed. No
hand-playtest yet.

---

## M8 trap perf + tex3d path fixes (2026-11-14)

Owner's second audit (trap lag + textures never loading) applied; `textures.py`
and `trap3d.py` only.
- **Per-frame repack gone**: `_truck_crashed` mesh is built once and reused
  (the old code wrapped ~15k faces in a new `Mesh()` every frame, repacking the
  CPU vertices and leaking `RW._ROWS`); the truck's crash fire is a
  `F.flame_mesh` for 28 s, the wreck TTL 28 s.
- **Blasts made cheap**: no more full-frame `F.sparks` on layer 2 (moved to
  `_fx.FX_LAYER`), smoke/dust ring replaced by `self.smoke_puffs` +
  `_blast_puff_fn` (cached 32x32 puff images, quantised radius, 60 px bounds),
  debris packed into ONE `Mesh` per frame, scorch discs cached in one mesh.
  Fireball shortened (5/4 lobes), streak count/shortened, barrel puddle uses
  `F.flame_mesh`. Truck smoke is emitted from `update` (0.24 s cadence, 56-puff
  cap) instead of draw.
- **Deviation (named)**: the scorch cache keys on `tuple(self.scorches)` rather
  than only its length, so decals keep updating after the 16-slot cap (a
  count-only key freezes once the ring buffer is full).
- **Textures**: `textures._root()` now falls back to the repo-root `assets/tex3d`
  when cwd isn't the repo (verified from `C:/Users/BIRIBEL`: root resolves,
  `concrete`/`snow` load); paletted PNGs are converted with `.convert(24)`
  before `array3d`.
- **GL is live here** (`gl_info().available True`, Radeon RX 7800 XT). Software
  mode still rasterizes the ground on CPU (~418 ms/frame probe) — do not judge
  perf there; GL probe with burning wreck + 3 blasts + debris: **15.9 ms/frame**.
- Gates: compileall, AE NORMALIZE, engine3d parity (worst 3.26%),
  `mission8_vertical_slice` 7.3 s (was 42.5 s), m7 + `--fast` smoke OK.
  Probe frames in `.qoder/tmp/trap_*.png` (scratch). Owner playtest:
  `python acaristan.py --dev-mission8-trap`.

---

## M8 trap: sniper beam, truck HP, real explosions, reloads, frag grenades (2026-11-14)

Owner's six-issue audit + drop-in patches applied (half of them had landed in a
prior session; this pass completed the render/update wiring and the HUD).
Files: `src/engine3d/rig.py`, `src/cutscenes/m6world3d.py`,
`src/missions/m8/m8_audio.py`, `src/missions/m7/raid3d.py`,
`src/missions/m8/revenge/{trap_brain,trap3d,trap_hud}.py`, `tools/smoke_test.py`.
- **Sniper line**: overwatch laser is now a depth-tested, segmented, camera-facing
  layer-2 ribbon out to 105 m vs Biribel's chest (+ optic glint + surface dot),
  so cover and the player occlude it. `_finished` wobble no longer terminates
  mid-air beside him.
- **Truck boss**: `TRUCK_HP 150 -> 580`, gunner 74 -> 110; engine/cab weakspot
  (9/15) vs rear armour (5/9.5); `pending(2)` keeps the wave open until the truck
  is actually crashed; smooth crash skid/nose dip, secondary cook-off, persistent
  burning wreck and a 35 s light.
- **Explosions**: barrel/truck/grenade blasts are now dicts driven by one
  `_draw_blasts` (multi-lobe `F.flame_mesh` fireball, `_fx.flash`, pool, dust
  ring, 3D shrapnel debris with bounce, cooling streak lines, dark alpha smoke,
  scorches). Barrels also damage the truck (`BARREL_TRUCK_DMG 260`).
- **Reloads**: `rig.os12_mag_mesh()` + `os12_mesh(with_mag=...)`, `nomag` flag in
  `m6world3d.hum`; OS-12 drops its mag (physics + ground pickup), swaps from the
  belt and racks under the receiver; Fallow 12 gets the shared shell-by-shell +
  pump-rack reload (`raid3d.sg_reload_pose` / `draw_sg_shell`).
- **Grenades**: soldiers wind up (`throw_t/throw_at/throw_dst`, arm pose, grenade
  in hand), lob a bouncing/rolling frag (`_grenade_mesh`, wall ray, fuze sparks,
  HUD diamond warning with edge clamping, cover-mitigated blast).
- **Deviations (named, minimal)**: `_fx.scope_glint` does not exist in
  `m6fx3d`, so the optic glint uses `_fx.glow(..., strict_occ=True)`; the smoke
  M8 wave loop now also calls `damage_truck(tr, 999)` — required by the new
  `pending(2)` rule, otherwise the gate sits in `w2` forever.
- Gates: compileall OK, AE NORMALIZE OK, **AE HOLD: OK**, engine3d parity OK
  (worst 3.26%), `test_faces3d` 6 OK, **SMOKE TEST: OK** (m7 + `mission8_vertical_slice`
  + `--fast`). Software probe drove the trap: grenade detonated, truck crashed +
  cook-off, barrel chain, OS-12 mag drop, both reload animations, laser lock, all
  while drawing; frames in `.qoder/tmp/trap_{grenade,truck_boom}.png` (scratch).
- Not yet: owner playtest in `--dev-mission8-trap` (feel of 580 HP, grenade
  cadence, reload choreography).

### Re-measured 2026-11-15 (same tree, headless probes)

- Fallow 12 full dry reload: **3.26 s**, shells seat at 0.47/0.91/1.35/1.79/
  2.23/2.67 s (0.44 apart), dry pump-rack at 2.95 s, mag 6 / reserve 18.
  Partial (2 shells into a mag of 4): 1.22 s, no pump. Same numbers in M7's
  `raid3d` scene.
- OS-12: 1.45 s, mag drop -> belt grab -> seat -> under-receiver charge all
  fire, 1 mag physically dropped, mag 30 / reserve 60.
- Truck: 580 HP; one shotgun blast into the **front engine** reads **72**
  (8 x 9), into the **rear bed** **40** (8 x 5); 2 wreck blasts on crash +
  cook-off 0.58 s later; persistent fire/smoke puffs.
- Grenade flush: soldier wind-up, 1-2 airframes, blast, cover-mitigated damage
  (player 100 -> 57 through open ground), 14 debris, scorch, HUD diamond.
- Frame cost of the burning wreck close-up with 6 live enemies: **18.4 ms GL**
  (software 398 ms). Removing puffs/blasts/debris moves it to 17.2-17.6 ms, so
  the new FX are ~1 ms and the software number is scene/camera, not FX.

---

## M7/M8 shotgun: bladed hold + a pump that actually slides (2026-11-13)

Owner's patches applied (his diagnosis was right on both counts) and verified;
the look itself still needs his eyes.
- **Where the hand was**: Biribel stood square, so `hold_frame`'s
  `ARM_REACH = 0.58` clamp lerped the left target fore->guard and parked his
  fist on the receiver (z ~0.20). **Where the wood was**: `shotgun_mesh()` baked
  the wooden fore-end in, so nothing could slide.
- `src/engine3d/rig.py`: `shotgun_pump_mesh()` (wood + 7 grain bands, centred on
  z=0) extracted; `shotgun_mesh(with_pump=True)` keeps the old look for films /
  MP / kill3d, `False` leaves the wood out for M7/M8.
  `src/cutscenes/m6world3d.py`: `hum(flags=("shotgun","nopump"))` -> pump-free
  rig with its own `|shotgun_nopump` GL spec key.
- `src/missions/m7/raid3d.py` owns the new shared kit: `SG_BLADE_YAW = 25`,
  `_sg_holds` (cached bladed solve -> rest pose / racked left arm),
  `_shotgun_hold` (+25 twist, head_y -22, spine-following rifle_p),
  `draw_shotgun_pump` (wood at `PUMP_REST_Z 0.350` -> `PUMP_BACK_Z 0.275`),
  `_pump_k` (`PUMP_DELAY 0.12`, `PUMP_DUR 0.32`). M8's trap scene just calls
  `R._sg_holds` / `R._shotgun_hold` / `R.draw_shotgun_pump` with the same
  `("m7player_sg", mode)` key (one cache, one solve).
- The gun is solved -25 deg in body space and the root is drawn +25, so the
  barrel still lands on the crosshair: **one extra cached re-aim pass** was
  needed, because the hold aims from the shoulder pocket (0.15 m off the grip)
  and one solve left the bore 1.1 deg off (measured). Re-aiming about the gun
  origin drops it to 0.0.
- **Measured** (real joints, full stroke, aim mode): left hand in gun space
  `(0, 0.025, 0.350)` -> `(0, 0.025, 0.275)`, i.e. 7.5 cm dead straight back
  along the bore with zero climb; `hold_report` support 2.0 cm at rest (hand on
  the front of the wood, 2 cm past the `fore` grip point) / 0.0 racked, arm
  clash 1.6 cm (< 3 cm). Ready mode reaches 0.330 -> 0.275 (5.7 cm: the lowered
  stance can't quite reach 0.350) and still slides on the wood.
- Gates: `python tools/ae_hold_check.py` -> AE HOLD: OK.
  `python tools/smoke_test.py --only m7,m8` -> SMOKE TEST: OK (m8 has no
  registered smoke checks, so also drew 6 frames of each scene headless:
  hip/ADS/pump, `_draw_player` hit 12x/6x, no exception).
  `compileall` clean; `ae_normalize --changed` lists none of the touched files.
  `check_boundaries` still reports W1 70 > 51, but from `core.console`'s lazy
  `missions.m2/m3` imports (pre-existing dirty tree); this pass adds no
  shared->mission edge.
- Not played: sign-off for hip + RMB aim in `--dev-mission7-raid` /
  `--dev-mission8-trap` is the owner's.

---

## M8 trap/kill: the flash no longer draws through Biribel (2026-11-13, unverified)

Owner's diagnosis + patches applied verbatim; NO gates run (owner's instruction).
`src/engine3d/gl.py` + `src/missions/m8/revenge/trap3d.py`.
- **Why it showed through the body**: `_fx.glow()` tags `draw.light = True`, so
  GL treated the muzzle halo as a streetlamp: `zeff - 0.45` depth cheat plus
  "anchor probe >= 0.75 -> vis = 1.0" (no per-pixel mask). At 0.15-0.45 m from
  the head/shoulder the whole bloom drew over him. The halo also sat on
  `_fx.FX_LAYER` (6), which outranks layer-2 actors on BOTH backends, and the
  3D mesh was submitted with `bias=-0.04`.
- **gl.py**: new opt-in `strict_occ` sprite flag in `_composite` - skips the
  <= 196 px centre probe and the `frac <= 0.12` fast path, culls at
  `frac >= 0.999` (fully behind geometry), otherwise masks per pixel. `light`
  stays untouched, so lamps keep the 0.45 m bias and the anchor gate.
- **trap3d**: `FLASH_S = 0.044` + new `FLASH_S_SUPP = 0.028`; `handheld_flash`
  rewritten - root vertices 0.004 m ahead of the tip, `bias=0.0`, halo on
  `layer=2` with `light = False` / `strict_occ = True`. The OS-12 (suppressed)
  branch is now a 6-sided axial bore dart (core_r 10 mm, throat 13 mm, wisps
  <= 16.5 mm) that stays inside the rig's 25-27 mm suppressor can, pale
  cream -> amber -> sooty rust, 12 px halo; the Fallow 12 keeps a 5-fin crown.
- Also: `_switch_weapon` clears `last_flash` (no flash on the other gun), the
  `_lights()` muzzle light is per-weapon (0.55 / 3.2 m suppressed vs 1.45 /
  5.5 m), `draw()` gates on `FLASH_S`/`FLASH_S_SUPP`, and `TrapScene._draw_fx`
  replaces the borrowed `RaidScene._draw_fx`: tracers are layer-2 3D
  cross-quad ribbons and flecks/flash arms use `layer=2` instead of layer-3
  unoccluded lines. `kill3d` inherits the fix through `T3.handheld_flash`.
- Not yet: smoke/compileall/unit/ae_ci, and the visual check in
  `--dev-mission8-trap` / `--dev-mission8-kill`.

---

## M8 Part 2 re-audit + the three gaps it left (2026-11-13, uncommitted)

The owner re-sent the Part 2 spec (twilight lighting, sandbags, kiosk, smoke,
dual guns, HUD, kill pacing). It was already applied in the "plaza fight
rebuilt" pass; this pass audited it line by line and closed the three things
it had actually left undone.
- **Already in the tree** (verified item by item): `set3d` FOG/LIGHT/SKY_TOP/
  SODIUM + `SANDBAGS` + `_fortifications()` (called in `renderer()`, with
  `CS.tractor()` still at `TRUCK_AT`); `trap_world` sandbag colliders,
  `KIOSK_AT`, `ray_hit_static()`; `m8_audio` `m8_smoke`/`_smoke_hiss`/
  `rifle_shot`/`smoke_hiss`; `trap_brain` the truck-gunner `los3d` fix, the
  smoke flush, `alive_in_wave()`; `trap3d` the Q/1/2/wheel swap, kiosk +
  barrier meshes, smoke rendering, 2.3 s climb, per-weapon FOV_ADS, the
  dual-weapon `_fire()` with `ray_hit_static` + the truck-gunner hit priority,
  the corpse-carry fix, the auto-shotgun on climb; `trap_hud` the kiosk blip,
  the weapon readout, the peripheral hit flash; `kill3d` 1.1 s / 15.5 CPS.
- **Gap 1 - `_smoke_can_mesh()`** was in the prose but in neither the code
  block nor the draw path: the canister was only a glow sprite. Added the
  mesh (a stubby cylinder) and it now flies on the arc and lies where it
  landed.
- **Gap 2 - the barrier arm never lifted.** The spec computes `arm_pitch`
  but `RW.put()` takes a yaw only, so the arm always rendered flat. There are
  now two meshes (`barrier_arm` / `barrier_arm_open`, the arm rotated 72 deg
  about its hinge with `rot_z`) and the open one is used when the lane is
  open. Frames `shots/m8_trap/gate_closed.png` / `gate_open.png` show it.
- **Gap 3 - `self.gate_open = True` in `_clear(1)`** (the plaza is clear, so
  the north lane opens). Note this makes the kiosk's "advance1" branch
  unreachable if the prompt keeps gating on `not self.gate_open`, so the
  prompt now gates on "wave 2 has not rolled in" (the phase) instead, and
  `_open_gate()` tolerates an already-open gate (it still starts wave 2 and
  takes the checkpoint). The kiosk is therefore usable during wave 1 (the
  rolling breach, <=2 stragglers left) AND in advance1 (skip the wait).
- The AK-74 stays out: the "rifle" slot is the OS-12 (5.56X45) and the flash
  is the bore-locked `handheld_flash`, not `flash_star` - both were the
  owner's own later instructions.
- Gates: `smoke_test.py` -> **SMOKE TEST: OK**, `test_m8_trap_mechanics` 10/10,
  `test_hold` OK, compileall OK. New regression:
  `test_clearing_wave_one_opens_the_north_lane`.

---

## M8: the muzzle flashes rebuilt (2026-11-13, uncommitted)

Owner listed five real bugs in the M8 flash code; all five are fixed.
`src/missions/m8/revenge/{trap3d,kill3d,chase3d}.py` (+ `m8_audio.py`,
`trap_hud.py` for the caliber).
- **1. The stick-figure arms are gone.** `_fire()` no longer appends to
  `self.flashes`, so the inherited `raid3d._draw_fx()` stops drawing the
  rigid 22 cm FLASH_ARMS sticks through the 3D flame on every player shot
  (the Guard shots still use that language - they are the raid's own look).
- **2. The flash is no longer stale.** `_draw_player()` now computes
  `_flash_basis = (tip, fvec, rx, ry)` from THIS frame's `joints["rhand"]`
  and `joints["rifle_m"]`, so the flame leaves the bore of the gun as it is
  held - not the previous frame's hip-height muzzle.
- **3. The bore is the gun's own.** `trap3d.BORE_LOCAL` holds the bore in the
  gun's frame: the Fallow 12's top barrel `(0, 0.090, 0.702)` (rig.shotgun_mesh
  `tube(0.017, 0.18, 0.70, 0.090)`) and the OS-12's suppressor can
  `(0, 0.005, 0.640)`. The direction is the bore axis
  `m_apply(rifle_m, (0,0,1))`, NOT the camera ray.
- **4. The flame is emissive.** `chase3d.flash_star()`'s 13 faces now pass
  `emissive=True` (they were being shaded by the dawn directional light into
  muddy dark red-brown), and the new `trap3d.handheld_flash()` builds every
  face emissive too.
- **5. The flash is handheld-sized.** `handheld_flash()` is a compact
  4-blade crown + axial jet fins + a soft bloom sprite: 24 cm for the
  Fallow 12, 14 cm for the suppressed OS-12, 42 ms, with a muzzle light in
  `_lights()`. (The old `flash_star` cone was 42 cm.)
- OS-12 caliber is now **5.56X45** (HUD panel + the loot toast "+N SH / +N 5.56").
- Gates: `ae_hold_check` -> **AE HOLD: OK**, `test_hold` +
  `test_m8_trap_mechanics` OK, compileall OK, `smoke_test.py` ->
  **SMOKE TEST: OK**. Frames in `shots/m8_trap/kill_flash.png` (gitignored):
  the kill scene's flash is a compact warm crown at the bore; the trap's is a
  small warm point at the muzzle (the third-person camera looks down the
  gun, so the flame is seen end-on).
- **Gotcha for the next session:** the rig's gun follows the BODY, and
  `body_yaw` eases toward `yaw` at 10/s - teleport the player and the gun
  keeps pointing where the body was for a second. A probe that sets `sc.yaw`
  must run ~40 frames before the flash will point where you expect.

---

## M8: the AK-74 is out, the OS-12 is everywhere (2026-11-13, uncommitted)

Owner: "remove the AK-74 / Guard akrifle in M8 and use OS-12 for Biribel and
all Guard NPCs" (plus the optional Bodi swap). Applied across
`src/cutscenes/m6world3d.py`, `src/missions/m8/m8_audio.py`,
`src/missions/m8/revenge/{trap3d,trap_hud,chase3d}.py`,
`src/cutscenes/m8films.py`.
- **`m6world3d.hum` learned `flags=("os12",)`** for biribel, `("guard", kind)`,
  `("ally", name)` and the plain `"guard"` key: the rig's own
  `engine3d.rig.os12_mesh()`, grip set `os12`, muzzle 0.64 m (as `ui/mp3d.py`
  has it). The guard branch writes `extra["rifle"] = "os12"` BEFORE
  `_guard_humanoid` (the spec builds the mesh) and then overrides
  `_weapon`/`_muzzle_z`/`_gl_spec_key` after it - without the `_gl_spec_key`
  the GL renderer reuses the old VBO. The `ak74` flag stays in the engine
  (it is a real asset; M8 simply no longer uses it).
- **Trap**: the "rifle" slot is the OS-12 (OS-12 / 9X39MM / 30 rounds, still
  the plaza combat tuning); Q/1/2/wheel swaps Fallow 12 <-> OS-12; every
  Guard carries the OS-12 (hold key `("m8_guard", kind)`); bodies give both
  calibres; the HUD panel is `cw="os12"`, `kind="stick"`, `reload_ms=90`
  (matching `weapon_panel.RELOAD_MS["os12"]`).
- **Chase + films**: the heli crew, the gun-truck/jeep crews, the foot
  soldiers, the captors, the funeral honour guard and the heli door gunner
  all take `flags=("os12",)`; `("guard","heavy")` is warmed in the chase's
  `begin()`.
- **Bodi (the optional block) IS applied**: in M8 he carries the OS-12
  (`m8films._bodi_gun`/`_bodi`, and the trap's own `_bodi_pose` - the raid's
  ally pose re-posed for the os12 hold keys, since `R._ally_pose` hard-codes
  the no-flags ally hum and would pose him for the m7rifle).
- Gates: `python tools/ae_hold_check.py` -> **AE HOLD: OK**, `test_hold` +
  `test_m8_trap_mechanics` OK, compileall OK, `tools/smoke_test.py` ->
  **SMOKE TEST: OK**, `ae_ci` -> **AE CI: FAIL** with the SAME reds as before
  this change (boundary W1 ratchet, D4/D6 greps, the pre-existing unit reds,
  the stale asset bake, the 346 goldens - identical count, so the OS-12 swap
  moved no golden - replay, loop parity, mission0); smoke, compileall, api
  snapshot, data validation, engine3d parity and **3D cutscene weapon holds**
  all OK.
  Frames in `shots/m8_trap/os12_*.png` (gitignored): the HUD reads OS-12 30/30
  and the Guard's OS-12 sits in both hands.
  `docs/ARCHITECTURE_MAP.md` updated (the flags, the M8 stage row, the
  controls).
- Still yours to eyeball in-game: `--dev-mission8-trap`, `--dev-mission8-chase`,
  `--dev-mission8-heli`.

---

## M8 Route 12 trap: the plaza fight rebuilt (2026-11-13, uncommitted)

Owner supplied the full drop-in replacement for the M8 trap set (audit + five
files) and a second pass on top of it (twilight lighting, sandbags, the toll
kiosk, the AK-74, smoke, the bore-aligned flash). All of it is applied.
Files: `src/missions/m8/m8_audio.py`, `src/missions/m8/revenge/{trap_world,
trap_brain,trap3d,trap_hud,set3d,kill3d}.py`, `src/cutscenes/m6world3d.py`
(one additive branch), plus a NEW `tests/unit/test_m8_trap_mechanics.py`.
No map, dialogue, timeline, save or mission-state changes.
- **The fight is now beat-based, not timer-based.** approach -> w1 (wrecks,
  floods on, gantry laser) -> advance1 (supply crate) -> w2 (the Guard convoy
  truck with hull HP: shoot the engine or blow the lane drum to crash it)
  -> advance2 -> w3 (the gantry-foot holdout) -> clear -> the ladder.
  Vasile comes over the PA per beat and appears on the catwalk at wave 3.
- **New Guard roles** (`trap_brain`): rifle, breacher (pushes inside 14 m),
  overwatch (gantry/watchtower sniper, laser lock, faster in the floodlights),
  officer (squad lead), gunner (rides the truck bed). The truck's gunner is
  hit through its own hull now (`ray_hit_static`).
- **Two guns** (`trap3d`): Fallow 12 (6) and AK-74 (30), Q / 1 / 2 / wheel;
  the AK needs a new `m6world3d.hum` "ak74" flag so the mesh and the
  `ak74` grip set match. Ammo pools per gun; corpses give both calibres.
- **Props**: fuel drums (chain detonation), the floodlight fusebox, the
  supply crate, the toll kiosk (E opens the north lane = the wave-1 ->
  wave-2 gate), a steel watchtower, Guard sandbag bunkers
  (`set3d.SANDBAGS`, read by `trap_world` too).
- **Guard smoke canisters** answer a camper: they break the overwatch lock
  and force a move.
- **Lighting** is now pre-dawn twilight (fog 22-210 m, ambient 0.28) so the
  floodlights, lasers, blasts and embers pop; `kill3d`'s intro/typing lock
  was tightened (1.1 s push-in, 15.5 CPS) and both scenes use
  `chase3d.flash_star` for the bore-aligned muzzle flash.
- Gates: `python tools/smoke_test.py` -> **SMOKE TEST: OK** (the M8 vertical
  slice plays meet -> trap -> gantry -> friends -> kill -> descent -> chase
  -> epilogue), compileall OK, new `test_m8_trap_mechanics` 9/9 OK, full
  unit suite 565 tests with the SAME 2 failures + 4 errors as before this
  change (proved by stashing: `test_m8_chase_scenery` 8 != 10 is the prior
  session's `chase_set.ROADSIDE_SITES`, plus m5 finale audio and m8 chase
  gun errors and the raw-loads check - all pre-existing).
  `python tools/ae_ci.py` -> **AE CI: FAIL**, all reds pre-existing and
  provably not ours: smoke/compileall/api-snapshot/data-validation/
  engine3d-parity/**3D cutscene weapon holds** all OK; the reds are the
  boundary W1 ratchet (70 > 51, every source is core/ui/cutscenes - none of
  them touched here), the D4/D6 greps, the unit reds above, the stale asset
  bake, the goldens (346; the golden set has NO m8 shots - it covers m1-m7,
  which the prior sessions' uncommitted work already moved), replay, loop
  parity and mission0 diff.
- Owner playtest still wanted: `python acaristan.py --dev-mission8-trap`
  (the waves, the kiosk, the AK, the smoke) and `--dev-mission8-kill`.

---

## M8 Route 12: the south road now leads out of the valley (2026-11-13, uncommitted)

Owner: the approach road "came out of nowhere" - a giant black hill sat on it
and the road died against it 55 m behind the player. Only
`src/missions/m8/revenge/set3d.py` changed (the set bake); no gameplay, map,
dialogue or timeline edits.
- **Root cause**: `hills.add(W7._bipyr(-40.0, 0.0, -240.0, 160.0, ...))` - a
  160 m-radius peak centred 240 m south, whose front wall reached z=-80, right
  where the straight road ran. Removed (verified gone in `git diff`).
- **Now**: `south_road_x(z)` is a valley S-curve (straight at the gate, then
  -76 + 18*sin, bulging east to x=-58 at z=-180 and back to -74 at z=-300);
  the road runs z=-310 -> the map edge (row 79), so it fades into the mist
  instead of hitting a wall. Two flanking ridges (x=-195 and x=+45, z=-255)
  frame an open pass (x in [-115,-30]); a far hazy ridge at z=-400 keeps its
  nose clear of the road end (r=95 at z=-370 would have swallowed it AND the
  valley lights - fog kills anything past 300 m, so the backdrop must sit
  inside that).
- **Dressing**: telegraph poles + sagging wires on the east shoulder
  (z=-36..-244), Route 12 sign at z=-44, dirt farm track branching west at
  z=-72 to a burned farmstead/silo at (-118,-108) (Bodi's Valea Seaca echo),
  distant valley town/highway lights (emissive, so they cut through the fog)
  at z=-265..-300, post-and-rail fences following the curve with a gap at the
  turnoff, and the perimeter hedgerow pushed 16 m off the road (the spiky
  diamond bush in the foreground is gone).
- **Two engine traps found** (see cerebrum): `Mesh.face` winding decides the
  baked normal (a wrong-way ground quad renders 2.5x too dark - all new ground
  quads go through `set3d._flat`), and `m7world3d._fence` is axis-aligned only
  (it would lay a diagonal rail as a 16 m x 3 m slab - the curve fence uses
  the new `set3d._rail_fence`, and the wires are thin tubes, `set3d._wire`).
- Gates: `python tools/smoke_test.py` -> **SMOKE TEST: OK**, compileall OK,
  AE NORMALIZE OK, `tests/unit/test_m8_chase_*` 30/31 - the one failure
  (`test_two_distinct_roadside_silhouettes_per_section`, 8 != 10) is
  PRE-EXISTING in `chase_set.ROADSIDE_SITES`, proven by stashing this change.
  Looked at the frames in `shots/m8_valley/` (gitignored).
- Owner playtest still wanted: `python acaristan.py --dev-mission8-trap`
  (and `--dev-mission8`) with the eyes on the road's south run.

---

## Cast: Andrei M. (2026-11-13, uncommitted)

`figure_kit.SPECS["andrei_m"]` (glasses, moustache, crew neck, short
sleeves, satchel, stacked bracelets, sole) flowing through `cast3d.spec3d`
into the engine3d rig; no mission/save/sprite changes.
- figure_kit: moustache polygon, rectangular glasses branch, 2D left-wrist
  bracelets (two black bands + three silver studs). Moustache darkened to
  (26,20,18) and thickened to `moustache_h=0.022` so it survives the zoomed
  out line-up; bracelet band/stud to (20,20,24)/(210,214,222).
- cast3d: forwards `moustache`/`moustache_h` **and `bracelets`**, maps
  `neck="crew"` → `crew`.
- rig: glasses frames 0.011 m with a 0.044 bridge and raised brows when
  glasses are on, `moustache_h` support, crew collar + satchel shoulder bridge,
  matching back strap + buckle, thin temple arms, slim bare arms/forearms/hands
  for short sleeves. Moustache box widened to 0.090 and pushed to z=0.1245
  (below the nose, clear of the glasses frames at z=0.1248). The stacked
  bracelets are built in `P["farm"]` (two bands at y -0.205/-0.242 + studs).
  **KNOWN**: `P["farm"]` is shared by both forearms (SLOTS 6 and 12), so the
  3D stack shows on BOTH wrists while the 2D sheet draws it on the left only
  - visible in `cast_compare.png`. Left-wrist-only in 3D needs a new
  left-only slot (slot 11 is the free right `uarm_acc` slot).
- `tools/cast_sheet.py` adds him; lineup centred (step 0.96, cam -11.4/fov 48),
  label fonts 22/9 so nine names/roles don't collide, portrait slug sanitised;
  new `tools/view_cast3d.py` turntable viewer.
- Generated `outputs/cast/{andrei_m,cast_lineup,cast_compare}.png` inspected:
  moustache and both wrist stacks read on the 3D model.
  Gates: unittest `test_faces3d` 6 OK, compileall OK, AE NORMALIZE OK,
  **SMOKE TEST: OK**.

---

## M8 chase: gunship arrival runs through CutscenePlayer (2026-11-13, uncommitted)

Owner's plan: kill the inline cutscene inside `chase3d.py` and run the gunship
arrival as a real M8 film on the house player (film key `"heli"`).
- New set `epilogue3d.command_room()`/`CMD_ROOM`/`command_lights()` (Guard
  situation room, Route 12 map, radio rack, field radio + desk mic).
- Four shots in `cutscenes/m8films.py`: `heli_road`, `heli_retardovici`,
  `heli_flyby`, `heli_lockon` (spline-derivative flyby, full-frame cut_to_play
  into the live camera). Registered in `meta.M8_SCENES`, `FILM_TIMELINES["heli"]`,
  `m8_audio.FILM` (+ `f_heli` bed), timeline `src/game/content/timelines/m8.heli.timeline.json`,
  fallback `meta.HELI_SHOTS`.
- `chase3d`: `_start_heli_cutscene()` now pauses and sets
  `STATE.request_m8_cutscene="heli"`; `on_heli_cutscene_done()` advances 55 m,
  spawns the orbit gunship. `flow.on_cutscene_done("heli")` hands back to it.
  Deleted `_cutscene_update`/`_draw_cutscene`/`_handset`/old finish.
- Fixed two real defects found on the path: (1) a stale duplicate
  `_heli_shoot` (spawn-dict copy) + old `_heli_update` shadowed the salvo-QTE /
  `_heli_crash_update` implementation and KeyError'd on `rocket_fired`; removed
  the 4.5 KB dead block. (2) `solve_arm_safe` cannot reach desk height
  (~0.25 m short), so Retardovici is seated (`_w.sit_pose`, seat 0.46) with
  authored upper-body keys.
- Owner revision applied: dark slate war room (plank floor, plain-color walls),
  cool steel-blue rim light instead of the red flood; shot 2 back to
  `epi_president` framing (~5.4 m, fov 38) for head+desk+map+rack; shot 3
  rear-quarter rig camera aimed forward; shot 4 adds `draw_vignette` so it
  matches the play frame it cuts into. `f_tv` bed kept for the room tone.
- Difficulty rebalanced: `HELI_HP=280`, `HELI_GUNNER_HP=18`, heli bursts
  7/8 rounds at 30% hit / 1.6 dmg with 2.3 s (1.95 s phase-2) gaps, 2 escorts
  in `SPAWNS[3]`, `ROCKET_DMG=40`, two locks (72% / 32%, 10 s apart).
- Interactive toolbox repair: `S.toolbox()`/`TOOLBOX_AT` on the trailer bed;
  look at it (ray vs 0.58 m sphere) + `E` → 2.4 s repair, side camera, Biribel
  on the right footboard with a wrench, spark ticks, +45 hull, 35% incoming
  damage; 2 charges per run, topped up at every checkpoint; Bodi barks when
  hull < 45 and turns to watch. Staging was moved off the original
  `(0.72,0.58,-0.15)` position because the rear wheel filled the frame.
- QTE retuned for fairness: `HELI_LOCK_S=1.5`, `ROCKET_HP=2`, `ROCKET_HIT_R=0.65`,
  `ROCKET_DMG=40`, `DODGE_S=1.7`; one missile per lock; closing speed 16 m/s;
  `rk["dodged"]` latches before impact and a dodged missile only detonates
  behind the rig; SPACE steers away from the missile's `target_lane`; HUD shows
  DODGED! / `SHOOT MISSILE (2/2)`. Map lowered 0.22 m so the red rail line
  clears the top letterbox bar.
- Verified: compileall OK, **SMOKE TEST: OK** (one transient network-soak socket
  failure on the first run, green on re-run; slice plays all 4 heli shots and
  asserts orbit resume). Software probe: rocket dodged at the earliest legal
  moment survives to its +24 m detonation with no hull loss from it; 2 LMG hits
  shoot it down; HUD prompt frames inspected. Flyby keeps tractor+Biribel framed
  but the chopper exits the top of frame at the 2850 ms flyover (design call —
  sound+shake carry it; playtest). Not played in the live app.

## M8 tractor chase: solid traffic, off-camera spawns, wreck avoidance (2026-11-11, uncommitted)

Owner: "the cars just go through the ones that are destroyed", plus no pop-in and
swerve around wrecks. All in `chase3d.py` (+ footprint constants in `chase_set.py`);
no engine/renderer/model/other-mission edits. Hit spheres, HP, fail rules, `SPAWNS`
timing, Bodi barks and the crossing blocker are untouched.
- Collision: `_resolve_contacts` = circle push-out in x/z (car/car, car/tractor+trailer,
  car/static-wreck, blocker as static), partial speed exchange (`CRASH_TRANSFER=0.6`),
  wrecks a live car on closing > `CRASH_SPEED=7` m/s (`_crash_hit` -> pile-ups), hull
  nick `TRACTOR_HIT=4` once per contact (rising-edge `_trac`). Radii `CAR_R=1.35`,
  `TRUCK_R=1.70`, `TRACTOR_R=TRAILER_R=1.60`, `WRECK_R=1.50` (from body/tyre spans).
- No pop-in: jeep/gun_truck spawn at `eye[2]-SPAWN_BACK` (350 m, past the 330 m draw
  cull) via `camera()` and drive in; gun_truck enters from +34 m side. Despawn widened
  to `DESPAWN_BACK=410` so an entering car isn't culled the frame it spawns (the old
  tz-160 filter deleted far spawns immediately -> smoke "chasers must spawn" failed).
- Avoidance: `_avoid_lat` looks 80 m ahead in-lane; swerves only if
  `gap >= speed*REACT_S + speed*(2r/LAT_MAX) + r` (reaction + one-car-width shift),
  else keeps the lane and takes the hit. Deterministic, no RNG. `CLOSE_MAX=16`,
  `LAT_MAX=5` keep entering cars on the road through curves (drifted +5 m at 30/4).
- Gates: 11 new `test_m8_chase_traffic` + 8 gun + 9 scenery = 28 OK; compileall OK;
  **SMOKE TEST: OK**. Live probe `tools/_m8_traffic_loop.py --software` (reel + per-car
  log in `outputs/m8_traffic/`): cars hold the lane (off <=2.1 m farm track), swerve
  around Route 12 wrecks, one pile-up wreck where spacing < reaction distance.
- Tradeoff for owner: a far spawn means ~19 s lead-in from spawn trigger to firing
  range (closure 16 m/s from 350 m). Tune `SPAWN_BACK`/`CLOSE_MAX` if the first wave
  feels slow. Owner playtest needed: `python acaristan.py --dev-mission8-chase`.

## M8 tractor chase: ADS added (2026-11-11, uncommitted)

Owner: "add ADS in the tractor chase in M8". RMB now holds aim on the pintle
LMG (`chase3d`): `aiming`/`ads` blend (11 up / 7 down), camera leaves the
over-shoulder hip view for a gunner's-eye view down the gun at its front post
(`ADS_EYE`/`ADS_POST`, gun-space), FOV 60->45, mouse gain -30%, bloom cone -55%,
muzzle climb -45%, shake damped. The hip orange reticle yields to the real
front post above ads 0.55; reload/dying/capture/ending force the sight down and
it returns if RMB is still held. HUD hint "LMB FIRE RMB AIM R BELT".
- The mesh's AA ring stalks block a blade-to-blade sight line, so ADS aims
  eye->front-post (see cerebrum). Sight line ~14 deg below gun axis is intentional.
- Gates: 6 new `ChaseAdsTests` + 8 chase-gun + 3 scenery = 17 OK; compileall OK;
  **SMOKE TEST: OK**. Live app loop (`tools/_m8_ads_loop.py`, scripted RMB/LMB)
  raises/lowers the sight on BOTH backends without skipping the chase; frames in
  `outputs/m8_ads_loop/`, sweep/hit-rate in `outputs/m8_ads_verify/`
  (24-round bursts: hip 0/6 trials hit, aimed 6/6).
- Fixed a pre-existing stale mock in `test_m8_chase_scenery` (`lambda *args` vs
  the `burn=` kwarg the scenery pass added); unrelated to ADS but blocked the gate.
- Owner playtest still needed: `python acaristan.py --dev-mission8-chase`, hold RMB.

## M8 chase: first shot skipped the mission — FIXED (2026-11-10, uncommitted)

Owner: "when i shoot on M8 tractor chase it just boots me STRAIGHT to the end of the mission".
Root cause: both muzzle-flash draw sites in `chase3d` called `cutscenes.m6fx3d.muzzle_flash`,
a helper that exists in neither m6fx3d nor its m5fx3d fallback; the first trigger pull raised
AttributeError inside `ChaseScene.draw`, and `missions/m8/draw.py` force-finishes the scene on
any draw fault -> `on_chase_done` -> epilogue film -> mission complete. Fix: both sites use the
proven `_fx.glow` muzzle idiom (as m1/draw3d). Regression
`test_m8_chase_gun.py::test_a_shot_renders_instead_of_faulting_the_scene` renders one frame with
a fresh shot + enemy flash. Gates: 8 chase-gun tests OK, compileall OK, **SMOKE TEST: OK**;
software probes drew first shot / enemy flash / reload / wreck / crossing / ending cleanly, and
the real app loop (`--dev-mission8-chase`, scripted 180-frame burst) stayed in `chase` with
`outro=False`. Owner playtest of a burst in the chase still needed.

## M8 tractor chase: the LMG went through Biribel — FIXED (2026-11-10, uncommitted)

Owner: "the gun goes through you in the Tractor chase scene". Root cause was geometric and
complete: the imported LMG's shoulder stock runs 24 cm behind the grip, mode `aim` anchors the
butt INSIDE the shoulder pocket, so ~24 stock verts sat in Biribel's chest at every yaw/pitch
(probe: 6.3-7.6 cm deep, 131k piercing vert-states over the route sweep). No stance can clear it
(sweeps over twist/spine/blade/pocket all failed: the grip must stay in reach of both hands).
- Fix = a pintle configuration, like a real mounted gun (M240D-style):
  `chase_set.STOCK_CUT_Z = -0.10` cuts the stock faces from the drawn split parts
  (`_lmg_split`); the receiver's own rear plate (raw z -0.094) survives and closes the gun, so no
  cap mesh was added; `GRIPS["lmg"]` now carries `pocket=(0.08,0,0)` (butt anchor out on the
  shoulder crest) and `fore/guard` moved to the feed tray left of the receiver.
  Both backends draw Biribel `rifle_on=False`, so the rig's uncut rifle copy is never visible.
- Second pierce found during verification: the reload `rack`/`rack_up` keys (spine 24/18,
  twist -14/-10) leaned the chest 3.9 cm into the FIXED pintle gun in the el 1.7-2.4 s band.
  Re-tuned to spine 6/4, twist -6/-4 (arm reaches the tray; the read is unchanged).
- `hold.py`: `hold_cached` now keys on `_grip_sig(weapon)` too, so tuning GRIPS in-process can't
  serve poses solved against the old grip points.
- Gates: `tests/unit/test_m8_chase_gun.py` (7 tests: stock cut, closed cap, aim envelope,
  reload blend, route/yaw sweep, hand-on-grip, stance keys) + chase_scenery + test_hold pass;
  compileall OK; **SMOKE TEST: OK** after reconciling the STALE M8 oracle (below).
- Owner playtest: `python acaristan.py` -> dev jump `m8*` chase (or play to it). Visual sign-off
  still needed: this agent could not view images this session (same as 2026-11-09).

## M8 smoke oracle reconciled to shipped gameplay (2026-11-10, uncommitted)

The smoke M8 vertical slice predated TWO shipped changes and died inside the kill beat, never
reaching the chase assertions (matches the 2026-11-09 note "do not change the kill choreography
just to satisfy this stale test; reconcile its expectations separately" - done):
- kill beat: rewritten to the shipped kill3d (one wounding hit; `DECISION_AT` window; second hit
  = "shot" or ENTER = "lowered"; `HANDS_AT` caption; witness `cine()` road/still close-out).
  Old `REACT_S`/`SLOWMO_S`/`PROFILE_S`/`ROAD_S`/`LOWERED_DIE_S`/`said_hands` no longer exist.
- chase beat: the 2026-11-09 armour pass made tyres take `TYRE_HP` hits and the blocker driver
  `DRIVER_HP`, so the one-hit "clear"-loop oracle no longer wrecked anything. Now bursts a tyre
  to zero via `TYRE_HP` and kills the blocker with `DRIVER_HP` hits.
- `M6 train draw failed (RuntimeError: probe draw failure)` printed mid-run is EXPECTED: the
  redeploy test deliberately raises inside a draw ("failing the run, not the mission"), and the
  check still passes. The printed pwsh exit code 1 on SMOKE TEST: OK is harness stderr noise.

## M8 tractor chase: LMG, wheels, armoured cars, set pieces (2026-11-09, uncommitted)

Owner still saw a repeating background, static wheels, and wanted an LMG instead of the shotgun.
- LMG: `assets/3D/light_machine_gun.glb` -> `tools/ae_import_lmg.py` -> `src/game/content/meshes/lmg.mesh.json`
  (bipod dropped), grips `engine3d.hold` GRIPS["lmg"], `m6world3d.hum(flags=("lmg",))`
  (falls back to the shotgun if the mesh is missing). `chase3d`: 100-round belt, 4.2 s reload,
  ~700 rpm, bloom cone + muzzle climb, `m8_audio.lmg_shot` (pool `m8_lmg`).
- Cars buffed: hp per part (`HP`, `TYRE_HP`, `DRIVER_HP`, `GUNNER_HP`); the driver sits behind a
  windscreen plate (`chase_set._armour`), the gun truck has steel bed walls; denser `SPAWNS`.
- Wheels: `chase_set.put_wheeled` splits wheel components off the vehicle meshes and spins them
  by an odometer (tractor, trailer with new round tyres, jeep, gun truck; wrecks lock).
- Background: `chase_set.ZONES` near-road set pieces (hamlet, woods, pond, kolkhoz, petrol station,
  cutting + overpass, bus stop + panel blocks, rail siding, border fence); power line skips the
  woods/cutting and changes sides at the ditch. Own RNG stream, wreck layout unchanged.
  The 2026-11-10 stock cut above alters only the drawn gun parts; the ZONES/wrecks are untouched.

## M8 tractor chase scenery variety (2026-11-09, uncommitted, superseded above)

Owner reports the tractor chase background repeats. `src/missions/m8/revenge/chase_set.py`
reused five field patterns across the whole route, farmsteads at every stop and
identical church villages five times; most landmarks were distant from the
rearward-facing trailer view. Now the four sections have two distinct nearby
landmarks each (farm gate/orchard, hay yard/pump house, Guard post/memorial,
freight depot/watchtower), different field palettes and a darker ditch track.
Farms end before Route 12; villages appear only twice. Eight final software
section captures in `outputs/m8_chase_unique/` rendered; changed scene pixels
range 6.6-25.8% versus the prior captures, but image viewing is unavailable to
this agent, so owner visual sign-off is still needed. Three focused unit tests
pass, compileall OK, changed Python LF/UTF-8. **Full smoke fails at a pre-existing
M8 kill-scene test drift** (`tools/smoke_test.py` expects `kill3d.REACT_S`, but
current kill3d removed it); it never reaches the tractor assertions. All earlier
smoke checks pass. Do not change the kill choreography just to satisfy this stale
test; reconcile its expectations separately. No unrelated edits rolled back.

## Balaceanu VO caption mismatch fix (2026-11-08, uncommitted)

Owner: "the TTS doesn't match what Balaceanu is saying in the narration box".
Root cause: the 13 TTS takes in `assets/voice/Balaceanu/` were recorded OUT of
spreadsheet order, so `voice.py`'s length-based `_align()` heuristic shifted most
lines. The broadcast mast beat (VO_009 "The prisoner is contained...") was playing
the take that actually says VO_011 "They'll see your face, Biribel...". Verified by
transcribing every take (faster-whisper base.en, scratch since removed; transcripts
kept at `assets/voice/Balaceanu/_transcripts.json`). Fix = the system's intended
mechanism: renamed each take's .ogg+.wav to its canonical `VO_xxx` (explicit names
always win, bypassing the heuristic). 12 unique lines named; VO_014 shares VO_006's
text/take; the duplicate VO_002 retake (old `7_04PM`) moved to `_retakes/`. VO_007
"Cut the feed!" gained audio it never had. `balaceanu_matches.txt` rewritten with
the verified mapping (LF/UTF-8). No dialogue/manifest text edited (canon: never edit
a recorded line). All 13 captions resolve to the correct file at runtime; VO_009
decodes 12.19s. compileall OK, **SMOKE TEST: OK**. Pre-existing unrelated reds:
`ae_normalize` crashes on root `_tmp_assets.py` (syntax error, not ours); ae_ci reds.
Owner playtest: `python acaristan.py --dev-mission3-broadcast-transition`.

## M3 Broadcast bridge dead-space pass (2026-11-08, uncommitted)

Owner: "a lot of dead space in the background and missing floors". All fixes in
`src/cutscenes/m3broadcast3d.py` baked sets (+ road/exterior camera tilt, outdoor
fog matched to sky); no timeline, dialogue, blocking or map changes. Dock: full
side returns + ceiling + wall ribs/practicals, widened and dressed back wall
(bulkhead lamp + conduit + pipes) so the open shutter frames a lit surface, not
void. Road: wet verge ground plane beyond the barriers, scrolling side blocks at
the lamps' 16 m/s, a second fogged skyline row, brighter dash; camera tilts down.
Exterior: lit entrance apron + bollard walkway, perimeter wall with gate gap,
stepped left/right wings, distant skyline, roof antenna; camera target lowered so
the facade base meets visible ground. Corridor: ceiling slab on the beam tops.
A back-wall glow sprite bled through the closed shutter (slat gaps) and was
removed — the emissive lamp box is geometry-occluded and clean. 5 broadcast unit
tests pass (seek determinism + corridor framing intact), compileall OK, standalone
**SMOKE TEST: OK**, 40 frames/backend in `shots/m3_broadcast3d/{gl,software}/`.
This session CAN view images: contact sheets + key frames reviewed on both
backends, no voids/floats/bleed. Changed file LF/UTF-8/no-BOM. Owner playtest:
`python acaristan.py --dev-mission3-broadcast-transition` jumps straight to the
five-shot bridge. Full ae_ci not run (known pre-existing reds).

## Office and medical GLB scenery (2026-11-08, uncommitted)

User requested six unused assets integrated: Zarya/tall Soviet PCs, CRT/LCD,
medkit and pill bottle. New `tools/ae_import_workstation_props.py` bakes all
six into `src/game/content/meshes/`; node transforms, embedded texture colours,
metre scale, deterministic face budgets, transparent glare removal and tagged
screen faces. `game/scenery3d.py` caches shared props/workstations and live
screen-only meshes, with procedural fallbacks at scene owners.
M2 upload/evidence PCs; M3 Comms/Archives/Broadcast desks, guard consoles and
cell monitor; M5 HQ signup/armory monitors + medical bench; M7 shared farmhouse
porch chest; shared M1 pickup helper upgrades existing bandage pickups across
missions. No maps, collision, interaction state, dialogue or health rules changed.
21 targeted tests pass (six new scenery tests), compileall/diff check and scoped
UTF-8/LF pass. GL/software M3 and GL M5 captures plus M2 upload/M7 porch captures
in `shots/scenery_props/`. Image input is unavailable to this model: appearance
needs owner review. Full normalizer still stops at existing scratch syntax line
13. Standalone **SMOKE TEST: OK**. Full engine gate: compileall, API, import,
text/data/timeline, frame budgets, replay-check, flash, software determinism
and holds pass; known baseline failures include M4 entity attributes, W1/D6
ratchets, M5 audio channel mocks and existing M7 motorcycle raw image load,
stale bake/replay/loop/mission0 drift. **AE CI: FAIL** (343/393 golden
mismatches in the dirty tree; scenery changes also intentionally change images,
no golden baselines regenerated). Both standalone and CI smoke pass.

## M3 Kill Order sniper sightline (2026-11-07, uncommitted)

Owner reports a targeting line through the cover block and an invisible
sniper. `m3ko3d._marksman` drew both a persistent beam and firing tracer
with a painter-layered 3D line, which can overpaint the slab. The guard's
projection was entirely behind the foreground pillar (render-difference
probe: zero pixels). Removed BOTH lines, kept the brief muzzle + stone hits,
shifted guard right onto a clear mezzanine firing bay, opened its rail and
added a local practical. Guard now contributes ~2,000 software / 1,724 GL
contrast pixels around the upper body between flashes. New regression asserts
no targeting line at any beat and visible silhouette with the guard removed
from a comparison frame. 14 KO/hold unit tests, compileall and both backend
40-frame captures pass. Final standalone **SMOKE TEST: OK** after the
light was scoped to the PA shot; owner visual sign-off pending.

## M3 Kill Order staging follow-up (2026-11-07, uncommitted)

Owner still saw actors stare at the door and Balaceanu's PA shot read badly.
Root cause: the stair shot allowed advance at 2200 ms but Biribel crossed
at 5300 ms; the PA lens initially missed the entrance and the lobby shot
had no connected threshold. Now stair minimum is 5400 ms in the timeline
and fallback meta; the lens follows both through the open portal and they
scan separate flanks on hold. PA shot has a cutaway stair throat, open portal,
separate timed entrance-to-cover routes, a pan from entry to speaker/overwatch,
and security-bay alarm dressing. Recorded lines unchanged. Eight KO tests +
five hold tests pass, timeline round-trip and compileall pass; 40 final GL
captures and 40 earlier software captures generated. Final standalone
**SMOKE TEST: OK**. Visual sign-off still needs owner; this model cannot
inspect the image captures.

## M3 door orientation (2026-11-07, uncommitted)

Fixed `src/missions/m3/draw3d.py`: north-only axis inference rotated lower
leaves of vertical double doors by 90 degrees (Comms, Archives, Kill Order).
Now follows contiguous D runs to concrete jambs on both axes, preserving the
cell armory's two-column wall. No map, collision or gameplay changes.
Four regressions in `tests/unit/test_m3_door_orientation.py` pass, covering
all five maps, both sliding axes and cache rebinding; compileall and scoped
LF/UTF-8/diff checks pass. **SMOKE TEST: OK**. Whole normalizer still crashes on
an existing line-13 scratch syntax error; ae_ci refuses another live lock
(pid 39632); did not steal it. Other working-tree changes left untouched.

## M3 Kill Order 3D bridge (2026-11-07, uncommitted)

Approved plan implemented in `src/cutscenes/m3ko3d.py`, routed by m3ko registry
wrappers with illustrated disabled/error fallback. Four shots: one-way breach
at 1150 ms, tread-supported descent (Volkov leads, separate lanes), pillar
cover/mezzanine marksman (actual muzzle ray terminates on pillar), empty dock
preview with existing m3_van asset. Shared textured materials, PS2 grade and
practical lighting. No mission state mutation, new dialogue or map changes.
Silent charge auto-advances; all lenses hard-cut. Meta/timeline agree.
24 KO/M3/hold regressions pass; compileall OK; 36 GL/software captures in
`shots/m3_ko3d/`. Stair regression checks actual sole geometry against steps,
not just root height; renderer tests check deterministic seeking and framing.
Standalone **SMOKE TEST: OK**. Full CI ran: FAIL (M5 audio unit errors,
M7 raw asset load, boundary/component/render-queue ratchets, stale bake,
golden/replay/loop/mission0 drift); no KO unit failures. Timeline round-trip,
API, holds and software determinism pass. No unrelated rebaselines made.
Repo normalizer still fails on existing scratch syntax; KO files LF/UTF-8.
Visual sign-off pending (model cannot view captures). Playtest:
`python acaristan.py --dev-mission3-kill-order`.
Archives stays reverted; earlier Comms and Molotov changes preserved.

Owner playtest follow-up: stair portal had a solid rear wall and routes ended
short. Replaced with genuine open aperture, displaced door leaf, extended
landing/corridor and both walks through z=5.9 to z>7. PA shot now has approach
then kneel, separated cover positions, side-biased camera, visible loudspeaker,
clerk counters/wall bays and distinct exit light. Removed searching beam that
could pass through cover. 25 targeted regressions pass; compileall and 36
captures/backend OK. New tests forbid wall sealing the exit and assert actual
passage/approach. Follow-up **SMOKE TEST: OK**; visual sign-off remains pending.

## M3 Comms visual upgrade (2026-11-07, uncommitted)

User says m3-comms graphics fall short of other 3D films. Service set now
uses shared ps2mat textured concrete/steel instead of plain large faces.
Added baked wall ribs, piping, recessed vents, ceiling structure, drainage,
rack modules/meters/handles/wiring, relay keys/paper and a physical warm lamp.
Lower ambient, stronger source-based warm/cool lights, small depth-masked
practical halos; radio insert has corner guards, buttons and a top control.
Animation, cast wardrobe, timelines and reverted Archives remain unchanged.
18 staging/hold/Molotov tests pass; compileall OK; 44 captures/backend succeed.
New regression asserts baked detail, textured surfaces and emissive sources.
Changed files LF/UTF-8 clean. **SMOKE TEST: OK**. Full CI still locked by another
run; repo normalization still crashes on existing scratch syntax error.
Visual sign-off still needs owner: this model cannot inspect image inputs.

## M3 Archives conversion reverted (2026-11-07)

User requested revert of the latest Comms -> Archives 3D conversion. Restored
original live-map cinematic and pacing; removed new film/test and Archives
preview option. Earlier service/radio staging and ghost Molotov fix preserved.
Old preview captures are historical only. Kill Order/Broadcast not converted.

## M3 ghost Molotov fix (2026-11-07, uncommitted)

Shared `entities.weapons.handle_throw_bottle` now rejects MISSION3 before
inventory, aim, audio or projectile side effects. M3 has no flight update but
its 3D FX renders the shared projectile list; firearm-equipped players with
nonzero bottle inventory could create a stuck ghost. Both RMB and G use this
handler. Two regressions cover all M3 weapons and preserve M1/M2/M6 throws;
unit tests + compileall pass; standalone **SMOKE TEST: OK**.

## M3 in-mission 3D staging, first bridge (2026-11-07, uncommitted)

User requested a proper 3D staging pass on the between-stage films, not the
intro/outro. First slice is **cell block -> Comms only**. New
`src/cutscenes/m3staging.py` draws a shared concrete service/relay set with
four lenses: exit wide, radio-handoff two-shot, power-on insert, Comms dolly.
Prisoner wardrobe, K-9 right-hand carry, left-hand radio IK, planted-foot
walks, deterministic seek/holds. `m3ops.py` wraps the four existing registry
IDs; original 2D takes survive under `ACARISTAN_CUTSCENE3D=0` / render failure.
Dialogue/takes and mission hand-off unchanged. Timeline + meta fallback have
hard cuts and auto-advance/quiet UI on the two silent action shots.

Follow-up playtest fix: one-handed rifle is now lowered/outboard with a
20 cm minimum radio-hand/gun-AABB gap in tests. Volkov's toss/retract stays
on his right side; recovery keeps the held arm and blends his turn away.
The old target path could penetrate the chest even with safe IK (solver
returns least-bad pose for impossible targets). This M3 prop is a radio;
user also called it a Molotov, so a separate Molotov scene remains unconfirmed.

9 staging + 5 hold regressions pass (`python -m unittest
tests.unit.test_m3_staging tests.unit.test_hold -v`), compileall OK;
24 fresh frames/backend captured by
`python tools/m3_staging_preview.py --backend gl|software` into
`shots/m3_staging/{gl,software}/`. Fresh engine3d parity OK (worst 3.26%). Changed
files normalize cleanly; whole-repo normalizer crashes on the pre-existing
untracked `_tmp_assets.py:13`. Follow-up standalone smoke: **SMOKE TEST: OK**.
Follow-up ae_ci refused: another run holds its lock; not stolen.
Prior full ae_ci: **FAIL**, broad failures (M4 entity attributes,
shared->mission ratchet, M5 audio mock/channel IDs, M7 raw asset load,
golden/replay/bake/mission0 drift); do not rebaseline those in this task.

Radio-handoff follow-up (user disliked the take): replaced the 840 ms float
with a 360 ms ballistic toss, visible wind-up, delayed receiving reach and
220 ms catch absorption. Locked two-shot (no competing dolly), with projection
regressions keeping the radio body inside frame and >18 internal pixels tall.
15 staging/hold tests pass; compileall OK; standalone **SMOKE TEST: OK**;
44 fresh frames per backend captured.
Recorded dialogue, timeline and unrelated M6 edits unchanged. Full ae_ci still
refused its live lock; repository normalizer still hits the existing scratch
syntax error. Changed Python files verified LF/UTF-8 without BOM.

**Needs visual playtest:** this agent cannot view image inputs. Jump directly
with `python acaristan.py --dev-mission3-comms`. Archives, Kill Order and
Broadcast bridges have NOT been converted. Pre-existing M6 working-tree
edits were left alone.

---

## M7 goat-escape bridge (2026-10-31, branch `walk/look-pass`, uncommitted)

Chores-complete film, so Bodi's "one of them got out" is watched, not told:
`src/cutscenes/m7goat.py` (5 shots: pen / slip / orchard / two-shot / Bodi) +
`src/game/content/timelines/m7.goat.escape.timeline.json`. `farmyard._chores_complete()`
requests it once from the trough and generator handlers; `meta.MID_TIMELINES`
(`MID_GOAT_ESCAPE`) registers it, `flow.on_cutscene_done` resumes chores without
moving the ladder, and `flow.film_music` keeps the farm cue. VO_345-347 moved
from `GoatRescue.__init__` into the film; the cream goat is hidden from the pen
after it. Gates: compileall OK, smoke OK (new `m7_goat_escape`), M7 unit 29 OK,
AE TIMELINE/VALIDATE OK. Not hand-played yet.

---

## M7 playtest fixes (2026-10-28, branch `m7/fallow-ground`, uncommitted)

Owner playtest list fixed in place (details: Obsidian `Sessions/2026-10-28 Call of Acaristan - M7 playtest fixes.md`):
- Shots aim along the crosshair before the kick; 8 lanes incl. centre; hard FX (`raid3d.py`).
- Allies carry a rifle (`m6world3d.hum` "ally" branch); Alex picks firing spots, 13 m leash (`raid_brain.py`).
- Guards fall, dogs roll and stay (`raid_world.dog_fall`).
- Raid ground, sky and hills cleaned (`m7world3d.py`).
- Bridge: stage `raidin` and film `m7.raidin` between prep and raid.

Gates: smoke OK, compileall OK, unit 485 OK (full suite before the copy, M7 28 after), boundary OK. `ae_ci` was 20/26 before the copy; not re-run. Still red: API snapshot, asset bake, replay, loop parity, mission0 diff (uncommitted engine/asset/baseline edits). `m7runner.py` now copies the shotgun helpers in instead of importing `engine.anim.figure_kit`.
Open: hand playtest; truck gunner hidden by his own truck box.

## Mission 7 "Fallow Ground" (2026-10-28, branch `m7/fallow-ground`, uncommitted)

All seven beats are implemented and headless-tested: 3D drop-off film, top-down chores and
prep, 2D runner film, playable 3D raid (`src/missions/m7/raid3d.py` + `raid_*`), 3D burning-farm
finale, radio choice writing `STATE.m8_route`, outro. Details: `docs/worklog.md` (2026-10-28) and
the implementation notes at the end of `docs/MISSION7_PLOT.md`.

Gates green: compileall, smoke (`mission7_vertical_slice`), unit 479, ae_validate/text/hold/
mission0, boundaries (W1 baseline now 51). `ae_ci` red only on bake/replay/loop: replay hashes
all of `STATE`, so the new M7 fields shift every segment, and m1/m2 also differ in camera/player
from the uncommitted M1 work, so baselines were NOT re-recorded.

Next: playtest the raid by hand (dev jumps `m7*`); record Bodi/Alex takes (`VO_219`-`VO_227`);
persist `m7_preps`/raid checkpoint; settle the doc conflicts ("Tomorrow night" vs M8 "at dawn").

---

## Investigating (2026-10-27 M1 dropoff cutscene "replays" report)

User reports the m1.dropoff cut (street drop-off after the briefing) replays
("same 2-3 shots repeating"; user says the van truly re-pulls-out). Could NOT
reproduce in any deterministic config: real `_legacy_frame` loop headless with
scripted SPACE input (idle / spaced / 30 Hz mash) plays the cut exactly once;
shot clocks continuous (offsets 0/+4300/+6600 applied in engine.py line 23);
goldens `gp.m1.dropoff.*` match. `finish_briefing` is the only `start_cutscene`
caller; update+handle_event are gated by `not gsm.transitioning` (app.py
~4164/~4203) so it cannot double-fire. Diagnostics shipped: `ACA_CUTSCENE_TRACE=1`
appends `start_cutscene`/`player_state` (player replacement = restart, shot idx,
start_time) lines to `build/cutscene_trace.log` (app.py `_cut_trace`/`_cut_watch`;
NOT inside CutscenePlayer/_CutsceneState/finish_briefing — the smoke test execs
those in bare namespaces). Also real, non-replay issues in the take itself:
shots 2-3 share one static hold cam (goldens 01/02 near-identical stills),
SPACE blocked by min_ms holds (4300/2300/2500), painter clamps at 9100 ms.
Cause confirmed by frames (not a double start): shots 2 and 3 painted the same
static wide street frame (golden `gp.m1.dropoff.01.t50` vs `02.t50`), so the cut
read as one shot repeating. Working-tree fix (uncommitted): three scales, beat 1
wide pan, beat 2 `m1_dropoff_follow` 1.6x on Biribel, beat 3 `m1_dropoff_entry`
2.4x at the side door (draw.py `_draw_dropoff_zoom`). Smoke OK; dropoff goldens
recaptured. Open: user confirms the cut reads right in play.

## Done (2026-10-27 M1 Volkov art, uncommitted)

User: "in M1, Volkov is drawn uglily". `_draw_volkov_topdown` (missions/m1/draw.py)
hand-rolled him like Enemy.draw (rotated coat polygon + hair circle + cig splinter).
Now it blits the cached figure_kit cast body — `_volkov_body`, the M4/M5/M6 recipe
(3x supersample, smoothscale 84x84, artpack.pose per facing, scale 0.232 on 64 px
tiles), feet on his post/run line over the guard shadow, walk bob on the body only.
`_volkov_turn` + `STATE.volkov_draw_angle` deleted, plus the stale smoke reset line.
Frames: shots/m1_volkov/. Gates: compileall OK, smoke OK; no golden covers tile 15,27.

## Done (2026-10-27 respawn fix, uncommitted)

M1 "invisible player after respawn" fixed: die -> Retry left `death_anim_phase=2`
+ stale tilt armed because `m1.start_mission()` hand-rolls its reset (no
`STATE.reset()`). `death_anim.reset_stale_visuals()` added and called from
`m1.start_mission()` (`entities/death_anim.py`, `missions/m1/main.py`).
Gates: compileall OK, smoke OK, headless die->retry->move probe OK (probe
script deleted after use). Bug logged as bug-106 in `.wolf/buglog.json`.

## Done (2026-10-27 M1 rework complete on this branch)

Branch `cutscene-holds`, merge `ef9302b`: WP8+WP9a+WP9b merged in from `m1/rework`
(its tip `1c9e8ac` is now fully contained here; that worktree has no further M1 work).
The M1 rework plan (`docs/MISSION1_REWORK_PLAN.md`) is executed WP0-WP9.

- What landed here with this merge: WP8 hard lights (`m1.hard_lights` LIGHTING pass,
  halos, flood/bay cones; soft lamp pushes removed from `LightBuffer`, grade kept),
  ambience bands (street rain+wind vs inside rain_inside/console hum/stockroom drips),
  `m1_audio` music hook (silent without `assets/music/m1_{infiltrate,combat}.ogg`);
  WP9a seeded rain + 13 m1 goldens; WP9b replay/loop/bake/D6 baselines + docs.
- Gates on the merge: compileall OK, smoke OK (3 new WP8 checks green),
  ae_level_check OK, golden 390/390, replay m1 OK, loop m1 OK, bake m1 OK.
- ae_ci reds are ALL pre-existing — proven by rerunning them at pre-merge `63839e2`
  (detached temp worktree) and at `m1/rework` tip: unit `test_gl_composite` 3x
  `GLRenderer.stats`, api snapshot +210, boundary lint 18, bake m2/m3 stale,
  replay m2-m5 divergence at t=1s, loop parity 1/7 (m1 is the 1), mission0
  engine-tree hash (91 files, fails on the branch too).
- Earlier on this branch: letterboxed presentation (`63839e2`, 1000x700 canvas +
  `present()`), MP version-skew refusal (`a5e5c98`), launcher/updater (`d1a833e`),
  M6 train viewmodel tint (`39b168d`), M6 top-down art pass (uncommitted work
  committed before the WP0-WP7 merge).

## Next

1. User plays the M1 flow once here (`python acaristan.py` or `--jump m1`; F9 exfil)
   and decides the merge to main. Nothing is pushed anywhere.
2. Optional M1 polish (user calls, all listed in `docs/M1_REWORK_HANDOFF.md`):
   street patrol + shutter guards facing each other; suspicion meter visibility;
   Volkov escape figure; CIOCAN speaker color; Q-brick binding; `files_already`
   timing; stockroom outer walls; supply the two music files.
3. M6 leftovers (see 2026-10-25 worklog): noman identity pass; `_mat_fill` tex3d;
   user review of the M6 intro shots.

## Done (2026-10-27 overnight CI sweep, uncommitted)

All seven pre-existing ae_ci reds from the list below are green on this
branch, verified with a full `python tools/ae_ci.py` (26 gates) + smoke.

- **B-041** (real defect, `docs/engine/BUGS.md`): context-free `GLRenderer`
  test construction had no `stats` dict once `_composite` wrote light stats;
  `SoftwareRenderer.__init__` now owns the shared `stats` dict. 6/6 tests.
- **E4 boundary lint 0**: `engine.ai.__init__` re-exports the
  bt/cover/senses/squad public names (B-021 pattern); call sites re-pointed
  in `m6/yard_brain.py`, `m6/yard_hud.py`, `ui/arena_view.py`,
  `engine3d/gl.py` to 2-level facades.
- **Stale oracles re-baselined** (content drift, proven by scratch-set
  self-reproduction first): api snapshot 616 names; `baseline_v2` replay
  m2–m5 (5/5); `baseline_v6` loop (7/7); bake m2/m3 rebaked (only
  `.bakeinfo.json` moved, art byte-identical).
- **mission0 pin re-frozen** `356f0326…` (91 files) for the Oct 21
  ai/collision subsystems, the Oct 26 MP/HUD sweep and today's facade —
  justified in `docs/engine/reports/phase10.md` ("2026-10-27 addendum").
- Smoke MP flakes: one extra standalone run — `SMOKE TEST: OK` (twice total:
  inside the CI run and standalone; the MP flakes did not reproduce today).
- Rule recorded in BUGS.md: re-run the oracle gates in the same session as
  any engine/public-surface change; stale oracles read as pre-existing reds.

Old list (fixed 2026-10-27): unit `test_gl_composite` 3x `GLRenderer.stats`,
api snapshot +210, boundary lint 18, bake m2/m3 stale, replay m2-m5 divergence,
loop parity 1/7, mission0 engine-tree hash.

## Context

- Main checkout `E:/Code/Call of Acaristan/First try` = `cutscene-holds` (this file).
  `E:/Code/Call of Acaristan/m1-rework` = `m1/rework`, tip fully merged; its
  untracked shots/saves/handoff noise stays untracked.
- Files carry CRLF at HEAD (core.autocrlf); pre-existing.
- Gates: `python tools/smoke_test.py` -> `SMOKE TEST: OK`; `python -m compileall -q src`;
  `python tools/ae_golden.py verify`; `python tools/ae_replay.py check --only m1`.

References: `.wolf/cerebrum.md`, `.wolf/anatomy.md`, `.wolf/buglog.json`.
