# Lessons

Preferences, gotchas and past mistakes. Grep it for the area you are working on; do not read it whole.

- Judge character animation in motion, not from single stills. The creator rejected a run cycle slowed down to a walk and a frozen tiptoe pose. Use `cast.walk` in the Shorts kit (planted feet, heel strike, toe push-off, start and stop) and round joints instead of overlapping boxes.

- Shorts kit staging: seen from +z, +x is screen LEFT, and lettering built the other way comes out mirrored. Indoors keep the cast sun shadow near .2, because the roof shades the whole room and dulls faces (Short 07 used .5). Measure peaks on stereo decodes: ffmpeg's mono fold-down reads 3 dB too loud.

- The creator prefers a grounded location for the loading crew. Extend streets beyond the camera move and keep rooftops or ground visible under airborne action. Check the full camera sweep for foreground occlusion and keep captions clear of the action.

- For Enemy POV continuity, sample the same world path on both sides of each camera cut. Check posed mesh vertices against the fixed crates during the full jump and fall. Thumbnail-size samples missed intersections on the first cut.

- For close prop contact in George, GL face bias can show the moustache through objects. Keep the shot-local low-bias face pass. Inspect the entire hand arc and quilt clearance between key poses.

- Render devlog thumbnails inside Acaristan’s engine with the actual game assets and presenter rig. The creator explicitly rejects AI-generated thumbnail images. Use outputs/devlog_01/work/ten_thumbnail.py as the reference.
- Devlog mic preference, 2026-12-21. Keep the original room noise and speech. The denoised result sounded worse to the creator. Use natural_mic.py as the reference for levels and edit fades. No speech enhancement, noise gate or hum filtering for future takes.

- Give every devlog miniature a moving subject, distinct materials and a readable background. The empty train horizon and repeated block city felt lifeless to the creator. See work/ten_cinema.py for the rebuilt shots.
- For the devlog, favor original animated props specific to each joke. The creator loves the custom CRT and tactical plan. The finale uses a longer music-led montage and a handmade thank-you banner in the actual game style. Keep names legible as the cast moves. Use real source becoming gameplay, physical interaction with subtitles and quiet beats. Keep Part 8’s retired premise out. Wait for the creator’s whole recording batch when asked.
- Filming a no-hit run requires disabling record_fresh_action.Driver._invulnerable() in the local subclass. That method refills HP and ammo on every tick. Use the actual damage trace and disclose scripted controls.

- In devlog close-ups keep a single mouth silhouette. Use tools/sebi.py presenter() for speaking Sebi. The game rig layers lip segments over its opening, which reads as a double mouth at this scale.

- For PC devlogs, capture gameplay here. The presenter is Sebi (CEO), a new character on the regular blocky in-game cast rig. Keep Biribel unchanged. Use the supplied photos as visual references only.
- Devlog direction: actual game locations, chunky pixel lettering with a hard shadow and one short joke. Avoid grids, numbered labels, badges, teal/gold dashboards and geometric backdrops.

- M8 finale stays additive. Preserve the existing plot, spoken lines and chase mechanics. Profile full update + draw before lowering resolution. The parked tractor needs resident rows and the moving portrait needs cached local-space rows, or CPU mesh packing dominates frame time.

> Last updated: 2026-11-29

## User Preferences

<!-- How the user likes things done. Code style, tools, patterns, communication. -->

- [2026-11-07] M3's between-stage cutscenes need proper 3D staging, not more
  effects over the old illustrated/gameplay-camera takes. User approved
  starting that pass; first implemented bridge is cell block -> Comms.
- [2026-11-29] Skip long verifications unless explicitly requested: no full
  `smoke_test.py`, no `ae_ci.py`, no repeated broad probes/gates. User says they
  take way too long. At most run a fast syntax check (`compileall -q` on touched
  packages) or one narrowly scoped check when genuinely needed; ask before
  anything slow. Do not treat standing "final handoff" gate commands in
  AGENTS.md as automatic for this user.

## Key Learnings

- [2026-12-01] A supplied geometry contract can contain literals that violate its own bounds probe: the tanker wreck's yaw-rotated front bumper and rear ladder reached x≈±4.16 m against an asserted ±4.05 m bound. Compute rotated + strut-halfwidth extents before applying, then clamp the offending placements - never weaken the probe to fit the code.

- [2026-11-30] PyInstaller `launcher` / `launcher.*` hidden imports must be scoped to the LAUNCHER analysis only: the game analysis has ROOT/ ahead of src/, so those names resolve to root `launcher.py` and log `Hidden import ... not found`. Keep them out of `game_hidden` (`tools/build_windows.py`).
- [2026-11-30] A frozen EXE force-killed with `Stop-Process` leaves an empty `crash_reports/hang-*.txt` marker (removed only on clean exit), which looks like a hang. For boot probes use `$p.CloseMainWindow()` and then check `crash_reports/` is empty.

- [2026-11-30] For a K-9 rig in a cutscene, `hold.MODES["ready"]` anchors the gun at the shoulder pocket and leaves a ~0.022 m support-hand gap on a hand-anchored carry pose; `"port"` anchors at the grip and solves to 0.000 m. Apply `life_pose` BEFORE `hold_weapon`/`_k9_stance` and pass `amp=0` to the actor, or the breath re-opens the gap. Verify with `tools/ae_hold_check.py`, not by eye.
- [2026-11-30] `tools/ae_d6_gate.py --update` writes the new baseline but computes its `problems` against the OLD baseline loaded before the write, so the `--update` run always reports the old deltas and exits 1. Rerun the plain command to confirm green.

- [2026-11-30] A host that fans out gameplay events to peers must also accept
  its own packet locally; otherwise the shooter sees no killfeed, hit markers
  or blood while clients do. Always pair `_send(pkt)` with `_accept_events(pkt)`
  on the authority side.

- [2026-11-30] A new baked gun needs three mirrored references kept in sync:
  the `*.mesh.json` meta landmarks, `engine3d.hold.GRIPS[key]`, and the MP
  rig's `HOLD_BY_RIG`/`_BAKED_STEM` entry. Story Mode's existing entry (ak74)
  must stay untouched when the new rig is MP-only.

- [2026-11-30] A UDP LAN scanner left unpolled while a match is open fills the
  OS receive buffer with stale beacons. On resume, discard the backlog and
  re-probe before trusting any room; never let two UI modules bind the same
  port - use one process-wide shared scanner. Beacons need bye packets and
  room_id/instance/machine/phase tagging to dead/joinable rooms from
  self-echoes.
- [2026-11-30] When a client interface gains a method (`MPRelayClient.target()`),
  smoke-test fakes must implement it too; a browser that reads `target()` each
  sync otherwise crashes with AttributeError on an old stand-in.

- [2026-11-30] `Font.render(text, False, color)` returns an 8-bit surface; any
  caller that still uses `pygame.transform.smoothscale` on text will crash with
  "Only 24-bit or 32-bit surfaces can be smoothly scaled". A `_CrispFont`
  wrapper must keep antialias=False but `convert()` (or `convert_alpha()`) the
  result to display depth before returning it.

- [2026-11-30] Font files are optional runtime assets, not code dependencies:
  `core.config._pick_font()` and `ui.kit.font()` candidate tuples must always
  degrade to Oswald/IBM Plex Mono, and build-time font download failures are
  warnings only. Never make a screen depend on a newly downloaded .ttf being
  present, and keep compact HUD text on IBM Plex Mono or `ae_text_check.py`'s
  21 fit slots fail.

- [2026-11-30] When the user supplies a diff and then explicitly CORRECTS one
  hunk in the same message, apply the corrected block, not the original diff.
  For the same-PC self-join host check, the rejection condition is
  `if not peer_machine or hmac.compare_digest(peer_machine, self._machine_tag)`
  (reject missing or SAME machine tag); the uncorrected diff had it inverted.
- [2026-11-30] `check_host_left_ends_session` is inherently timing-sensitive:
  it ages `_last_recv` then calls `update()` once, so a packet arriving in that
  same frame re-arms the watchdog and fails the assertion. It flakes
  intermittently in `smoke --fast` and passes on rerun; not a code regression.

- [2026-11-29] Profile writes must go through `profile_store.save()`/`_write()`;
  a direct `json_store.atomic_write(PROFILE_FILE, ...)` produces an unsigned
  file that `load()` silently resets to a fresh wallet. Tests that forge a
  wallet on purpose must re-sign with `_sign(_normalize(data))`, and tests that
  expect a tampered file to be rejected should write it unsigned.

- [2026-11-29] Hand-written unified diffs in user requests can carry stale
  "old" lines from a different tree revision. When the context applier reports
  NO MATCH, compare against the actual file and rebuild the hunk with the tree's
  real old text while keeping the requested new values - never weaken the
  applier or silently drop the change. Two `core/appearance.py` hunks
  (`shotgun_synthetic`, `pistol_redline`) needed this.
- [2026-11-29] `tools/ae_hold_check.py` has a pre-existing baseline failure on
  five m5/m6 support-hold shots. Verify before blaming a new change by reverting
  only the suspect patch (reverse hunk file + backup), rerunning, then
  restoring. Cosmetic rig additions (harness/camo/headgear) do not touch the
  IK support-hand solver.

- [2026-11-29] `tools/mp_net_soak.py` measures network impairment through a
  proxy, but direct P2P UDP candidate exchange bypasses that proxy entirely
  with zero latency, which breaks the lag-shot and TCP-fallback assertions.
  When testing proxy behavior, disable `_send_client_udp_candidates` /
  `_send_host_udp_candidates` (and `_start_client_udp` for blocked-UDP runs) so
  all datagrams stay on the proxy. Do not "fix" the game to ignore direct UDP.
- [2026-11-29] PyInstaller names the entry module after the script file. A root
  `launcher.py` whose code does `from launcher import ...` works in dev (src/ on
  path) but in a frozen EXE the entry module shadows the `src/launcher` package
  and the import returns the script itself. Use a generated shim entry with a
  different module name and load the real CLI file under an alias (bundle that
  file as data) - do not rename the package.
- [2026-11-29] `GLRenderer.flush_to()` drops to an 8-bit SDR readback and forces
  `bloom = 0.0` whenever ANY CPU sprite callback is queued. A "volumetric"
  effect built from `add_sprite` callbacks therefore looks flat in GL. Build
  big gameplay FX from GPU-native `add_dynamic` geometry + `add_particles` +
  layer-6 `_fx.glow` instead, and verify the queued sprite count stays zero.
- [2026-11-29] Boundary E4 forbids game/UI code from importing
  `engine.<pkg>.<module>` directly. When a pure helper submodule (e.g.
  `engine.render3d.blast_sprites`) is meant for game-side use, re-export its
  public functions from `engine.<pkg>/__init__.py` and import through the
  package (`import engine.render3d as _bs`) - then re-record
  `tools/ae_api_snapshot.py record`. Do not weaken the checker.
- [2026-11-29] `arena.hitscan3d()` zone must come only from the sphere actually
  hit. An old post-check promoted any impact above 1.40 m to `head` by comparing
  its height to fixed 1.60/1.15 centres, so level fire at `EYE_H_3D = 1.48`
  became a 1.45x headshot even when the head sphere was missed. Symptom:
  players die instantly despite "body" hits. Verify with a direct level-shot
  probe (`hitscan3d(..., pitch_deg=0)` must return `chest`), not just gameplay.
- [2026-11-29] When applying hand-written diffs with a context-matching applier
  that uses the `@@ -N` hint to break ties, two similar functions can collide:
  a hunk for `make_input` (`msg["w"] = ...; if cycle: msg["c"] = 1`) landed in
  `make_action` because its hint was closer there, duplicating flags while the
  real function got none. Always re-verify wire codec roundtrips after applying
  protocol patches (`make_action`/`parse_action`, `make_input`/`parse_input`),
  not just `compileall`.
- [2026-11-29] Articulated GLB import for the SZ-84 bomb: `sz84_case_bomb.glb`
  is right-handed (glTF +Z = front handle/latches, -Z = hinge/open lid),
  engine3d is left-handed (+Z away), so mirror Z and flip triangle winding, and
  centre/ground from `case_base` not from the open lid's bounding box. Cluster
  each moving node group independently into `meta.part_faces` so the lid/guard/
  lever/dial/wire never weld to the base; store `pivots`, `keys` and
  `lid_closed_deg` in `meta` for runtime articulation. One shared
  `bomb_rig_state()` must drive FPV, TPV IK and the world bomb or the three
  views drift apart mid-defuse.
- [2026-11-29] `tools/ae_import_k93d.py` APIs for new importers: `_scan()` returns
  `(vertex_index_triple, material_id, group, uv_hint)` (indices into its raw
  vertex list), NOT coordinate points; `_cluster()` expects
  `(idx, mat, group, uv_hint, rgb)` with a colour resolved by `_face_colour()`
  (after `_textures(g, binbuf)`), and returns faces as `(idx, rgb, group)`.
  A bomb/weapon importer copied from an older `_scan` contract fails with
  `TypeError: 'int' object is not subscriptable`.
- [2026-11-29] Smoke gates that iterate `AR.ARENAS` for floor weapon pickups
  must use `AR.maps_for_mode(AR.MODE_TDM)`: adding the two Defusal maps to
  `ARENAS` breaks those checks because Defusal loadouts come from the Buy Menu.
  Also the pre-existing real-only monitor has `CHAT_POOL = []`, so smoke must
  not inject "fiction" chat, and STUN DNS threads from `net.udp_punch` are not
  port-forward route searches in `check_mp_host_and_portmap`.

- **Project:** first-try
- **Description:** Top-down action game by **Retardovici Inc.**, running on the in-house
- **GL depth is painter-layer encoded** (`gl_FragDepth = ((7-layer)+lin)/8`).
  Raising a mesh to layer 7 makes it win every depth comparison. Never merge
  the held viewmodel into the world pass this way: `_composite` then treats
  every lower-layer sprite box overlapping the gun as occluded and takes the
  subsurface copy/restore path (snow: ~16 ms/frame). Keep the separate
  overlay pass.
- **Sprite callbacks can declare their true extent.** `fn.bounds` (exact pixel
  box, blob shadows) or `fn.bounds_m` + `fn.bounds_cap_px` (metres at the
  sprite's scale, lamps/haze/glow) shrink `_composite`'s depth box 4-20x.
  The generic `SPRITE_REACH_M = 3.5` box is far too big for small glows.
- **pygame.image.frombuffer is ~free but cannot flip.** FBO readback is
  bottom-up, so `frombytes(..., "RGBX", True)` stays; `frombuffer` only pays
  off for already top-down data.
- **M6 live set replay:** `m6world3d.pack_memo/ready/replay`; the train body
  is excluded (moving part) and the animated sprites are replayed by
  `TrainScene._draw_static_lights(train_offset=, snow_n=, beacon=True)`.
  `prepare()` builds the memo during stage load so the cut does not stall.
- **GL depth is painter-layer encoded, so layer-6 sprites need a physical
  depth test.** `gl_FragDepth` mixes the painter slot with linear z; world
  geometry can never be nearer than a layer-6 light. `gl._render` now packs
  physical depth (0..64 m) into the colour target's unused alpha
  (`u_depth_alpha`, opaque targets only) and `_composite` tests tagged
  `fn.light` sprites against it. The 3×3 anchor gate is enough; the 5×5
  version doubled the combat composite cost. Window glows/haze are
  anchor-gated but `light_soft` (no per-pixel background copy).
- **engine3d poses are dicts, so a hold can be composed from two of them.**
  `POSES["kneel"]` has no weapon hold (arms down, `rifle_p=40`), so a kneeling
  sniper looks unarmed. To shoulder a rifle on a kneel: start from
  `POSES["kneel"]` and copy only the spine/head/shoulder/elbow/rifle keys from
  `POSES["aim"]`, leaving the hip/knee keys from the kneel. `m6world3d.actor`
  then applies `life_pose` idle motion on top, so pass `amp=0.0` when the
  shoulder/optic contact must stay exact.

- **M6 top-down dressing is baked, flat and gated by the grid.** Floor variety,
  litter, steel plates and the exit thresholds live in `decor._floor_variety /
  _litter / _flat_detail` and are painted into the cached ground surface (zero
  per-frame cost). Litter only lands where `_open_spot` finds open floor, so a
  flat item never reads as cover or collides. Per-frame additions (lamp
  housings, IFF lamps, pickup ticks, exit lamps) draw after the light pass and
  measured +1.1-1.4% frame time in an interleaved A/B (raw run-to-run noise on
  this machine is +-30%, so never compare two separate bench runs).
- **M6 rail 2.5D is pixel-bound even on GL.** With six live Guards and ten
  settled corpses, GL draws took 54–71 ms (flush ~10; art decode 12–21;
  lighting 13–18); the existing 2D painter took 9–10 ms. A 90% internal
  resolution still took 47–57 ms and visibly changes pixels. `draw._td3d_gate`
  selects the fast 2D painter *and its aim camera* for rail by default;
  `ACA_M6_RAIL_25D=1` restores 2.5D. Offscreen culling and software-only
  settled-corpse mesh caching help the opt-in/fallback but do not fix GL's
  per-pixel work. Use interleaved camera-matched probes, not separate runs.
- **M6 Guards carry a red IFF lamp** (same as the 3D train Guards): drawn after
  the light pass so a Guard in the dark stays a red pin; `decor.hides()` keeps it
  from showing through a tall prop. The wave status uses M5's `_draw_m5_plate`
  (slot x 214-554); the searchlight exposure chip sits right of it at x 562.

- **A peeled mission submits for real, never through the whole-painter host.** A
  mission's `game_draw` that calls `submit_frame` from *inside* a hosted
  `CustomDraw` flush submits after its FLOOR/DECAL layers were already drawn, so
  the world vanishes while the HUD (a later layer) still paints. `core.game_core`
  must call `_gr.frame(..., submitter=lambda q, x, y: mN.game_draw(x, y))` for
  that mission - nested submit is only a safety net for tools.
- **`engine.render2d` static layers must declare the bake's padded world.** The
  baked world PNG and `core.staticlayer` both pad the map up to whole chunks
  (`engine.assets.bake_chunk_layer`: 1792x1472 M1 map -> 2048x1536), and the
  callback paints floor past the map border. `StaticLayers.define(world_size=)`
  with the raw map size clips that edge chunk to 256 px, so the border strip
  renders as bare background (M1 golden: 7 % px, max diff 24).
- **M8 pintle LMG irons are obstructed; ADS is a gunner-eye -> front-post camera.**
  `lmg.mesh.json` carries AA ring stalks (gun-space z~0.07/0.18, y up to 0.241)
  sitting ON the rear-blade -> front-blade line, so a notch-and-post sight
  picture is blocked. `chase3d.ADS_EYE/ADS_POST` put the eye at the gunner's
  head and look at the front post top; eye and gun turn together on the pintle,
  so the post stays on the crosshair at every yaw/pitch. The sight line runs
  ~14 deg below the gun axis: do NOT "fix" that by tilting the gun (`pe` offset)
  - `_hold_at` clamps to PITCH_LIM and the pierce regressions sweep that
  envelope. Everything in the chase is ground-level behind the trailer, so the
  depressed sight line costs no usable aim envelope.
- **A probe that imports `app` must catch SystemExit.** `src/app.py` ends with
  `sys.exit()`, so module-level probe code after `import app` never runs unless
  the import is wrapped in `try/except SystemExit` (as `tools/m6_loop_probe.py`
  does). Symptom: the probe prints only the pygame banner and no results.
- **engine3d bakes the face normal into the colour, so quad winding matters.**
  `Obj.__init__` shades each face ONCE with `light.shade(col, nrm)`; a ground
  quad wound the wrong way gets a downward normal and k = ambient - sky
  (0.34 in the M8 set) instead of ambient + diffuse*0.42 + sky (0.83) - it
  renders 2.5x too dark. `quad_xz` winds up; a hand-built `m.face([...])` must
  too (order: left-south, left-north, right-north, right-south).
- **A weapon mesh and its grip set must be chosen together.**
  `m6world3d.hum(key, flags=...)` picks the mesh: "rifle" = the K-9 (grip
  "k9"), "lmg" = the LMG, "shotgun" = the Fallow 12, "os12" = the rig's own
  OS-12 (grip "os12", muzzle 0.64 m - as `ui/mp3d.py` has it), "ak74" = the
  code-authored AK-74 (grip "ak74", `cast3d.ak74_asset`). A flag with no
  branch (or no flag) leaves the rig with NO gun at all - the arms pose, the
  weapon does not exist. The guard and ally branches need the same care:
  `_guard_humanoid` builds its rifle from the spec, so the flag has to write
  `extra["rifle"] = "os12"` (the mesh AND `_weapon`/`_muzzle_z`/
  `_gl_spec_key` after it, or the GL renderer reuses the old VBO).
- **Emissive faces skip the fog in BOTH backends** (`_emit`: `if not em and
  depth > fs`; the GL shader sets the fog flag to 0 for emissive). Distant
  window/light quads therefore stay full brightness at 250-300 m, which is the
  only way to read a far-off town through the M8 set's fog (fog_end 300).
- **Everything past `fog_end` becomes exactly the fog colour**, so a "distant
  ridge" beyond 300 m is invisible (it matches the fogged ground). A backdrop
  hill only reads if its near slope is inside 300 m; keep its footprint clear
  of anything the player must see in front of it.
- **A muzzle flash is culled if the muzzle is off-frame.** The M8 over-the-
  shoulder camera collapses its boom in tight spots, and the rig's muzzle can
  then sit 40 degrees off the view axis - the flash mesh is correctly queued
  (the renderer counts it) but projects off-screen and draws nothing. Check
  the flash from an open stance before blaming the helper.
- **The rig's gun follows the BODY, and `body_yaw` eases toward `yaw`.**
  `raid3d._move` mixes `body_yaw` into `yaw` at 10/s, so a probe (or a
  teleport) that sets `sc.yaw` must run ~40 frames before the gun - and any
  bore-aligned flash - points where you expect. `joints["rifle_m"]` is the
  gun's rotation matrix and `joints["rhand"]` the trigger hand: the bore is
  `hand + m_apply(rifle_m, BORE)` and the bore axis is
  `m_apply(rifle_m, (0,0,1))`.

- **GPU bloom is a cascade, not independent levels.** `gl_post._run_bloom` must
  sample the PREVIOUS level's result (`src_tex`) as each level's horizontal-blur
  source. Reading that level's own `ta` (its vertical-blur write target) works for
  level 0 by coincidence (`ta == src_tex`) but levels >= 1 read an f2 texture that
  has never been written — its bytes are whatever GPU memory the driver recycled.
  Symptom: M5 Print Works went magenta/rainbow only AFTER an m5x 3D cutscene
  (whose 614x345 frames reused that memory); with cutscenes off the memory was
  zeroed and the frame looked fine. A pass that only forces `bloom=0.0` (M5
  quarter, when CPU items exist) never exposed it. When a colour bug depends on
  "some earlier scene ran", suspect uninitialised GPU/FBO memory in a pass that
  only some hosts execute, not shared shader state.

- **A PostPipeline's bound source texture must outlive the whole `render_to`.**
  `PostPipeline.bind_source` may bind `r._active_color_tex`, which is the
  per-pipeline `_atmos_tex`. Calling `_drop_atmos()` anywhere between bind and
  `_draw_final`/`_run_bloom` (e.g. accidentally placing it in `_ensure_bloom`,
  which also calls `_drop_bloom()`) releases that texture's `mglo`; the next
  `tex.use()` fails with `AttributeError: InvalidObject ... use`. Keep
  `_drop_atmos()` in `release()` and `_ensure_atmos()` only. Also: a `"""` line
  is not a unique insertion anchor in gl_post — insert shader strings BEFORE
  `_FINAL_FRAG = """#version 330`, never after its opening delimiter.
- **Applying hand-written unified diffs with wrong hunk counts:** `git apply
  --recount` still consumes the following file header when a hunk's old count is
  wrong; `git apply --ignore-space-change` does not bridge CRLF/LF. A small
  context-matching applier (strip `\r`, search the whole file, replace) is
  reliable, but empty old-sequences (`@@ -N,0`) must be avoided — they insert at
  the hint's first index, so a pure-add hunk needs a neighbouring context line.
- **`tools/sync_arch_map.py` has no `--help` flag.** Any argument (including
  `--help`) triggers a full regeneration that rewrites hand-written prose into
  a condensed style, producing a ~500-line diff. To undo, capture `git diff`
  bytes with Python (`subprocess.check_output`, write `wb`) — PowerShell `>`
  redirects decode as cp1252 (mojibake `§`) and write UTF-16 with CRLF, so
  `git apply -R` rejects them. Update the map with targeted `edit`s instead.
- **Animation endpoint tests must respect beat boundaries.** At exactly
  `hit_s`, `mansion3d._andrei_death_anim` has already left the player-shot
  backpedal branch and entered the shared pinned-rack shake, which adds ±0.025 m
  jitter; `assertAlmostEqual(off[0], ANDREI_RACK_DX, places=3)` fails although
  the travel curve is correct. Use a tolerance sized to the next beat's jitter.

- **M8 TrapScene/MansionScene BORROW RaidScene methods by assignment** (class
  attributes like `_ground_move = R.RaidScene._move`), they do not subclass it.
  Any NEW RaidScene helper called from a borrowed method must also be borrowed:
  adding `_anim_ctl`/`_debris_ctl` to RaidScene._move/_player_pose/hp without
  `_anim_ctl = R.RaidScene._anim_ctl` on TrapScene and MansionScene crashes the
  first M8 update with `AttributeError: ... object has no attribute '_anim_ctl'`.
- **Verlet ragdoll friction belongs once per step**, not inside the constraint
  iteration loop. Applying ground friction each of 5 iterations bleeds horizontal
  momentum ~5x and pins the body at a ledge instead of falling off it.
- **Never put a frozenset (or any set) as a public default argument** when an API
  snapshot tool hashes `inspect.signature`: its repr ordering depends on
  PYTHONHASHSEED, so record/check disagree between processes. Use `None` and
  resolve inside the function.

- **A humanoid rig auto-grounds every frame**: `Humanoid.build`/`pose_world`
  snap the lowest foot vertex to `pos[1]`. Any gait whose leg span shortens at
  stride split (straight knees + big hip swing) makes the body pogo vertically;
  compensate with a cosine-derived positive `lift` on sprint only, and keep walk
  lift at 0. Also: never gate an IK solve on a per-frame `abs(left.y-right.y)`
  threshold when both feet are already on flat ground.
- **`pose_world` returns only 5 world joints** (pelvis/chest/head/lhand/rhand);
  the other limb nodes live in `places` (left uarm 4, thigh 7, shin 8; right
  uarm 10, thigh 13, shin 14). Build ragdolls from `places` + matrices, not from
  those 5 joints plus default standing offsets, or rest lengths break for
  crouched/aiming/scaled actors. Ragdolls also need min-distance constraints on
  shoulder/hip/knee pairs, or they invert into origami.

- **`MultiFloorNav` has three caches that must invalidate together.** Since
  2026-11-19 the string-pulled waypoints (`_pulled_cache`), static neighbour
  tuples (`_nbr_cache`) and the dynamic-obstacle `_blocked` bytearray are all
  derived state: `_sync_blocked()` rasterises `_dyn_boxes`/`_dyn_circles` once
  per `_dyn_ver`, and `_static_neighbors()` caches geometry WITHOUT the blocked
  check (it uses `_layer_step_raw`) so it survives a pure dynamic-box change.
  Invalidate `_nbr_cache` + `_pulled_cache` on `add_link` and `_pulled_cache` on
  both dynamic setters; forgetting either makes paths reuse stale geometry.

- **When an LRU evicts "entries not live this frame", the just-added entry must
  count as live.** In `engine3d.gl.GLRenderer.add_resident()` the eviction pass
  runs before the new entry is appended to `_res_draw`, so a frame that queues
  more chunks than the cap (M6 yard: 196 chunks vs cap 128) evicts and releases
  the VAO it just created, then queues the released handle -> hard crash with
  `InvalidObject ... render`. Include the new key in the live set (`| {key}`).
  Same pattern applies to any cache whose "in use" set is assembled before the
  current insertion is registered.

- **One GLB can feed several rigs via path-aware face tagging.** `chase_set._load_glb(path, return_paths=True)` prefixes each face with its node path, so `maru_gunship_parts()` splits root nodes `heli_fuselage`/`heli_tail_boom`/`main_rotor`/`tail_rotor` 1:1 in metres (no bake, procedural `flight_fx` meshes are the missing-asset fallback). **Roll polarity is opposite across the two submit paths:** `CS._xf`/`_rot_rt` apply `rot_z(+roll)` while `flight_fx.heli_matrix` applies `rot_z(-roll)`, so every shared gunship submit must pass `-hroll` or a banked airframe tilts the wrong way. `gunner_eye`/pintle/seat anchors must come from the GLB info dict (`floor_y=0.574`, `pintle_top=(0,1.26,0)`), not the old procedural offsets.

- **Cutting a GLB hull by a y-range can tear the roof.** `_vip_open_body` removed faces up to `y=2.45` (above the roof eave) with nothing behind the hole, so night sky leaked through the opposite side and the standing actor punched through the lintel. Keep the doorway recessed (`y 0.56..2.02`), SEAL a dark interior box behind the cut, and place the actor below the lintel (`POSES["crouch"]`). Also: from a third-person camera, an airframe hovering over a balustrade occupies the rail footprint - move the hover outside the rail (`x=12.4` vs `x=+9.0`) instead of trying to crop it. For a door-gunner view, the eye must sit on the doorway threshold (`lx=0.96*tanh(3.2*sin(rr))`), not the center aisle, or cockpit pillars block the target.

- **[2026-11-21] Both FPV and film gunship paths now read the GLB anchors (supersedes the earlier "FPV no longer reads GLB" note).** `chase_set.maru_gunship_fpv_parts()` clips the same `maru_gunship.glb` faces for first person (drops `cabin_b_pillar_*`/`quarter_mullion_*`/`a_pillar_*`/`windshield_center_mullion` and eye-level rocket pods/tubes/pylons, clips rear walls/doors to `y<=1.04`, lights `avionics_*`), and `put_maru_gunship(..., fpv=True)` submits it under a separate `maru_fuse_fpv[_burnt]` cache key. `flight_fx.draw_cabin_and_gun` and `m8dutyfilms._gunship(..., fpv=True)` both use `info` anchors (`floor_y=0.574`, eye `floor_y+1.06`, `pintle_top`, `pilot_seat`, `roof_beacon`); the old `FPV_*` local constants are now fallback-only. Shared submits must pass `-hroll` (CS `_xf` uses `rot_z(+roll)`, FX `heli_matrix` `rot_z(-roll)`). For sightline work edit the clip sets/eye formula, not the old procedural offsets. Also: rockets now fly in pure world space (`dir=normalize(vel)`, no `hvel` addition/loft), so smoke trails behind the nose; lead-intercept guidance at launch and every tick via `_heli_vel()` + `_rocket_intercept()` (solves `|(tgt-p)+vh*t| = s*t`), current speeds `ROCKET_V=22`/`ROAD=28`/`AIR=26`, `ROCKET_DMG=18`; hit sphere only 0.90 m (no free heat cooling on a rocket kill), road gate `dz>90/58`, relaxed to `60/36` mid-`rk_tele` windup, `<=180 m` ground / `220 m` air (rpg/aa active 185 m), `+-72 deg`, and the HUD lock diamond only inside 105 m. Flight altitude for the road canyon is 21.0 m cp1-2 / `ALT=19.5` cp3-4 with fog `(0.0028, 0.0, 2.2, FS.FOG)`; `flight_set` lightens night albedos, uses FOG (12,17,30) 130..560, and focuses lamps 55 m ahead along the aim direction. `e["rk_tele"]` is separate from bullet `tele`, so rocket windups do not re-roll the RNG or re-check range.
- **[2026-11-23] GL `light` sprites get a hard horizontal ground cut when their anchor is above ground.** Use `phys_occ=True` with an `occ_bias` around the sprite radius (`rad_m * 0.8..0.9`, or `max(0.8, rad_m * 0.9)` for ground spills) for blast flashes and fireballs so nearby foreground ground does not clip the bottom half along a depth scanline.

- **[2026-11-23] Owner-supplied ridge patch had two import/draw-time traps.** A parenthesised generator cannot be concatenated to a tuple (`(x for ...) + (y,)` raises `TypeError` at import) - wrap it in `tuple(...)` when extending an existing generator-built constant such as `ridge3d._PAD_LIGHTS`. Also `ridge3d._off(dx, dz)` returns a 3-tuple `(x, 0.0, z)`, so `for (mx, mz) in (_off(...), ...)` fails at draw time; unpack `(mx, _my, mz)`. Render the owner's contact-sheet probe before declaring a visual patch done - neither error is caught by `compileall` or `smoke --only m8`.

- **[2026-11-24] A missing render pass can be a truncated file, not a logic bug.** If a function ends mid-expression and a queued-delta probe reports 0 (e.g. `m8duty_crowd.draw_maru_with_crutches` stopped at `cuff_m = _basis_from_xy(...)`), check the file tail before debugging conditions/caches. Probe shape: compare `len(getattr(r, "_dyn", getattr(r, "_tris", [])))` before/after calling the draw helper - `delta=1` confirms the final `r.add_dynamic(...)` now runs. `compileall` and `smoke --only m8` both pass on a truncated tail, so only the delta probe catches it.

- [2026-11-28] `tools/mp_net_soak.py --lag-shot-check` is a 2D-input contract: it moves the mover with `K_s` and aims via mouse coordinates derived from `ArenaView.cam_x/cam_y`. With Direct-3D (`F_LOCAL_MOVE`), `K_s` is camera-relative and mouse aim is ignored, so the "off-line target" condition never arises. `smoke_test.py` pins only that subprocess to `ACA_MP_2D=1`. Also: an OTS convergence probe with heavy recoil can legitimately miss by a few millimetres - the recoil-lifted crosshair may clear the head sphere, and converging on the wall behind is correct (do not add aim-snap to satisfy such a probe).

- [2026-11-27] `GLRenderer.add_line3d` discards vertex Z: `SpriteBatch.render` encodes every line at `_enc(layer, z=0.0)` (layer 3 = 0.500), which passes over layer-2 walls/players, so bullets and rings punch through cover. Any depth-correct gameplay line must be a real mesh (`add_dynamic` camera-facing ribbon on layer 2 for tracers, 4-vert floor quads on layer 1 for rings), never `add_line3d(layer=3)`. When a baked static set's geometry changes (e.g. removing SPAWN_PAINT), bump its `static_scene` key or the old bake is replayed forever.

- [2026-11-27] Direct-3D MP movement must be scaled once at the SIM layer, not in the view: `AR.MOVE_3D_MUL=0.45` is applied in both `ArenaSim._step_player` and `Predictor._speed_for` only when `F_LOCAL_MOVE` is set, so host and prediction stay identical and 2D/bots keep the legacy px/tick speeds. The 2D `_collide` truncates `int(dx)`/`int(dy)` (a 4.5 px/tick move lands as 4 px), while `_collide_f` stays float - account for that when measuring parity. Gait/breath thresholds in `arena_view3d`/`arena_fp3d` are in px/tick of the OLD scale and must be retuned together (bob `/3.4`, sprint `>4.4`) or walking plays the sprint gait.

- [2026-11-27] A gun's bore tip is a 3-D vector, not a scalar Z: `ui.mp3d.gun_muzzle(rig)` is the owner of exact gun-space `(x,y,z)` and `mp3d.hum` publishes it as `h._muzzle`; `engine3d.rig.Humanoid._placements` uses it through the rifle matrix `R`, keeping the `_muzzle_z`/y=0.015 fallback for casts that only set the scalar. Never hardcode muzzle Y in a viewmodel spec. In `arena_fp3d.compute_frame`, GL `loc_cols` (c0/c1) must be the exact algebraic match of the sequential `xform` (all `sp` terms negative) or recoil shears the viewmodel off `muzzle_world`. Tracers spawned during update() must be ANCHORED on first draw to the current-frame live muzzle and stepped by at least 16 ms, else frame 0 is zero-length and later frames detach from the barrel.

- [2026-11-27] Any snapshot ingress path must reconcile client prediction, not just feed `MatchSession._accept_snapshot`. `_pump_udp_client` (UDP) and `_update_client` (TCP) both need `_reconcile_local`, guarded by a wrap-safe "newer tick" test (`sess._seq_after`) so reordered/duplicate snapshots cannot rewind the predictor. Death/respawn is a discontinuous host teleport: `Predictor.push` must no-op while `dead` and `reconcile` must drop `pending` when `dead` changes, or up to 64 death-screen inputs replay from the new spawn. The 2D/3D views also disagree on the respawn HUD field name: `ArenaView._draw_remote_respawn` reads `_respawn_remote`, so an override that writes `_respawn` silently loses the remote countdown.

- [2026-11-27] `smoke_test.py --only mp,arena,match` fails `check_mp_host_and_portmap` with `AttributeError: STATE.reduced_motion`: that field is only set by an earlier full-suite check (smoke_test.py:2235), so a bare subset never creates it. Always verify multiplayer with the FULL `python tools/smoke_test.py`; don't "fix" the test by adding the attribute. The direct-3D arena view is not exercised by smoke at all - probe `ArenaView3D.draw()` in OTS and FP on both backends.

- **[2026-11-27] Off-phase GPU sprites must set `_gl_spec = {"kind": "noop"}`, not omit `_gl_spec`.** `m6fx3d.beacon()` omitted `_gl_spec` during its OFF phase (58% of its cycle), so `SpriteBatch.partition` treated every OFF beacon as a CPU sprite and forced `GLRenderer.flush_to` onto the 2x-readback + `_read_depth` + `_read_phys8` + CPU `_composite` + `upload_bg` + `bloom=0.0` slow path on 100% of frames in M6 `train3d`, M6 `yard3d`, and M8 `flight3d`. Also `train3d._renderer()`/`_snapshot_for_blend()` compared `(r.w, r.h)` against `buffer_size()`: once `perf_governor` called `set_active_scale(<1.0)`, `(r.w, r.h)` never matched `buffer_size()` again, triggering a per-frame `resize()` AND permanent 35% `_resolution_blend` double-vision ghosting whenever the camera moved. Always compare against `(r._tex_w, r._tex_h)` and use `perf_governor.apply(r, resize=False)` on already-scaled 3D hosts.

- **[2026-11-27] `net/protocol.parse_events` silently dropped EVERY event** with `int(float(ev[3]) & 0x7FFFFFFF)` - `float & int` raises TypeError and the `except` discards the entry, so EV_HIT/EV_KILL never reached `MatchScreen` on real clients. Cast first: `int(float(ev[3])) & 0x7FFFFFFF`. Also: a 3D head-zone hit at y=1.62 m geometrically enters the upper torso mesh (head AABB starts ~1.67 m), so authoritative `zone == "head"` / EV_HEADSHOT must still map `hit_slot = 2` for the skull impulse while the hole stays on the exact struck polygon. Hand-written owner diffs can contain wrong hunk counts, missing blank context lines, context lines that disagree with the file (`self.head_wound` vs `is_headshot`) and whole omitted hunks: apply by exact context matching and assert each hunk's old sequence occurs exactly once before writing.

- **[2026-11-28] ModernGL `fbo.use()` resets `ctx.viewport` to the full FBO texture size, breaking `set_active_scale(<1.0)`.** Every GPU pass (`SkyPass`, `SpriteBatch`, `ParticleBatch`, `DecalPass` in `src/engine3d/gl_sprites.py`, plus all `gl_post.py` passes) must set `ctx.viewport = (0, 0, r.w, r.h)` immediately after `fbo.use()`, and every shader sampling `u_pdepth` (`_SPRITE_VERT`, `_SPRITE_FRAG`, `_SURF_FRAG`, `_PART_FRAG`, `_DECAL_FRAG`) must multiply screen UVs by `u_uv_scale`. Without the viewport restore, `PerfGovernor` tiers 2–5 (`scale < 1.0`) render all sprites/rings/glows into the full 1000×700 FBO while `PostPipeline` crops the bottom-left `(r.w, r.h)` sub-rect, teleporting Biribel's `tac_ring` + shadow up-right at ~2× scale project-wide.

## Do-Not-Repeat

<!-- Mistakes made and corrected. Each entry prevents the same mistake recurring. -->
<!-- Format: [YYYY-MM-DD] Description of what went wrong and what to do instead. -->

- [2026-11-11] M8 chase: spawning chasers far back (past the draw cull) is only
  half the job — `_enemy_update` also CULLS enemies behind `tz - DESPAWN_BACK`.
  The old `tz-160` filter deleted a 350 m spawn the same frame, so smoke failed
  "chasers must spawn on the farm track". Spawn distance and despawn distance
  must be reconciled (`DESPAWN_BACK = SPAWN_BACK + 60`). Also: a proportional
  lateral steer (`step=(want-x)*dt*rate`) lags a curving `road_x`, so the actual
  lane offset overshoots the clamped avoidance target by ~speed*curve/rate on
  bends — clamp the TARGET, but expect the body to swing wider mid-swerve.
- [2026-10-24] A "PS2 revert" request can already be undone: check
  `git diff <pre-revert> HEAD` before restoring anything. 3260f70 dropped the 3D
  PS2 path and 75294cd restored it; HEAD was byte-identical to 57acb6c.
- [2026-10-26] Do not judge a mission peel by "the frame draws": if the world
  disappears but the HUD stays, the mission is still hosted as a whole painter
  (nested submit after its layer's flush). Check `_gr.queue().pending()` after a
  frame and `_gr.static_layers().stats()` for `built: 0`. Also diff only the
  golden tail - `ae_golden --only m1` renders 54 shots, so read the reported
  failure ids, not the count.

- [2026-10-28] M7 raid shots: take the aim ray before recoil and camera kick, or the shot lands above the crosshair. The over-the-shoulder camera sits ~0.85 m right of the body centreline, so test targets must sit on `_aim_ray()`, not on the player's centre.
- [2026-11-13] `m7world3d._fence` is axis-aligned only: it lays each rail as
  an axis-aligned box sized to the segment's BOUNDING BOX, so feeding it a
  diagonal segment turns the rail into a 16 m x 3 m slab. A fence that follows
  a curve needs its own polyline builder with yaw-aligned rails (see
  `set3d._rail_fence`). Same trap for a "sagging" wire built from `box()`: a
  yaw-rotated box stays horizontal, so the sag reads as a step - build a thin
  tube along the segment instead (`set3d._wire`).
- [2026-11-13] `STATE.m8_trap_cp` is the trap scene's resume point and it
  LEAKS between scenes and unit tests: `trap3d.begin()` reads it, so a test
  that sets it (or a previous run that died mid-fight) starts the next scene
  at checkpoint 1/2 instead of 0. Reset it in test setUp and after a
  checkpoint change.
- [2026-11-13] The M8 trap scene's borrowed `R.RaidScene` methods read
  `self.turn` (the raid's betrayal beat) - keep `self.turn = None` in
  `_setup` even though the M8 scene never uses it, or the borrowed
  `handle_event`/`_move` raise AttributeError.

- [2026-11-15] Weapon-swap animation is split by pipeline: 2.5D shares
  `game.topdown3d.apply_swap_pose(pose, k)` (campaign `m1.draw3d._body` for
  every player draw + `ui.arena_view3d`); 3D owns its own `_swap_pose` in
  `m8/revenge/trap3d.py`. The weapon mesh must flip at the midpoint, so
  `_switch_weapon` updates `self.weapon` immediately (tests/HUD/toast) while
  `_draw_player` keeps drawing `_swap_from` until `swap_u >= 0.5`; `_fire`,
  `_begin_reload` and ADS are gated on `swapping > 0`. Keep the `instant=True`
  path for the climb (snapping mid-swap would strand the old mesh).

- [2026-11-19] `cutscenes/revive3d.step()` owns `scene.hold` and zeroes it on
  its inactive (`who is None`) path. A caller that only wants its animation
  decay (e.g. M7 `raid3d._hold()`'s pinned-Alex beam-lift) must save/restore
  `scene.hold` around the call, or its own hold accumulator resets every frame
  and its completion timer is unreachable. Before "re-enabling" a mechanic,
  check whether a shared helper silently writes the same mutable field.

- [2026-11-20] `tools/sync_arch_map.py` regenerates the ENTIRE `<!-- AUTO:sigs --> ... <!-- /AUTO:sigs -->` block, so a hand-written note placed inside it is silently dropped (the old `_CONTRAST`/stucco textures note vanished). Keep prose OUTSIDE those markers; when regenerating a stale map, diff against a backup and restore any dropped prose BEFORE re-running `--check`. §8.1 rows belong to `map_assets3d.py` but that tool PRESERVES existing row text, so hand-edits there are safe.

## Decision Log

<!-- Significant technical decisions with rationale. Why X was chosen over Y. -->

- [2026-10-24] **3D PS2 kept, 2D PS2 dropped.** The 3D pipeline (engine3d, M5 3D
  cutscenes + `cutscenes/ps2mat.py`, M6 yard3d/train3d/bloc3d, `m6films`,
  `m6fx3d`, `m6world3d`) keeps the PS2 look. The top-down game never had a PS2
  pipeline in history and must not get one: M6 top-down matches the house art
  (art-pack tiles, hard edges, dark ambient), no pixel-art/affine/dither filter.
- [2026-10-25] **One art source for the top-down game.** M6 floors and walls come
  only from the art pack (`artpack.tile` / `artpack.wall`, `tools/make_art_pack.py`),
  never from `assets/tex3d` (that set is for the 3D side). New looks are added as
  new tile codes (`sn`/`st`); existing tile bytes stay fixed because M3-M5 goldens
  depend on them. Light follows M5: falloff pools, a white-balanced torch, hard
  bloom discs. A lamp on pale snow must stay under ~1.4x (`_COLD`), or it clips
  to a white blob. Signed off by the user.
- engine3d painter layers: a higher layer ALWAYS paints over a lower one (both
  backends; GL gives each layer its own depth slice). Terrain on layer 0 cannot
  hide layer-2 props: anything buried in it or behind a crest shows through and
  slides with parallax. Terrain that props stand on or behind (M7 hill rings)
  must be layer 2 and closed (back slope). Flat ground can stay layer 0 if no
  prop goes below y=0.
