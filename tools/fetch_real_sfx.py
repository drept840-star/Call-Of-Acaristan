"""Download, trim/slice, normalize, and encode real recorded SFX into assets/sfx/.

Sources (all royalty-free, commercial-safe, no attribution required):
  - Kenney's Sound Pack (CC0 1.0 Universal) via gamesounds.xyz
  - Sonniss GDC 2015-2023 Game Audio Bundles (Sonniss GDC Royalty-Free License) via gamesounds.xyz
  - lavenderdotpet/CC0-Public-Domain-Sounds (CC0 1.0 Universal) via GitHub raw

Raw downloads are cached in build/sfx_cache/ (gitignored).
Processed game-ready OGG Vorbis files (44.1 kHz stereo) are written to assets/sfx/
along with assets/sfx/CREDITS.md.
"""
import concurrent.futures
import io
import math
import os
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
import wave

import numpy as np

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_DIR = os.path.join(REPO_ROOT, "build", "sfx_cache")
OUT_DIR = os.path.join(REPO_ROOT, "assets", "sfx")
FFMPEG = shutil.which("ffmpeg") or r"C:\ffmpeg\bin\ffmpeg.EXE"
OUT_RATE = 44100

GS_BASE = "https://gamesounds.xyz/"
LAV_BASE = "https://raw.githubusercontent.com/lavenderdotpet/CC0-Public-Domain-Sounds/main/"


def gs_url(rel_path):
    parts = [urllib.parse.quote(p, safe="") for p in rel_path.split("/")]
    return GS_BASE + "/".join(parts)


def lav_url(rel_path):
    parts = [urllib.parse.quote(p, safe="") for p in rel_path.split("/")]
    return LAV_BASE + "/".join(parts)


# ── Source downloads (id -> (url, license_tag, pack_label)) ──────────────────
SOURCES = {
    # === FOOTSTEPS ===
    # Concrete / Asphalt (Tovusound boot on asphalt + Levan soldier concrete + Kenney concrete)
    "fs_asphalt_seq": (
        gs_url("Sonniss.com - GDC 2017 - Game Audio Bundle/Tovusound - Edward – Foleyart Collection Add-On Extended Footsteps/015_Foley_Footsteps_Asphalt_Boot_Walk_Fast_Run_Jog_Close.wav"),
        "Sonniss GDC 2017", "Tovusound - Extended Footsteps",
    ),
    "fs_conc_1": (
        gs_url("Sonniss.com - GDC 2016 - Game Audio Bundle/Levan Nadashvili - Soldier Footsteps/FS Concrete Soldier Crouch N02.wav"),
        "Sonniss GDC 2016", "Levan Nadashvili - Soldier Footsteps",
    ),
    "fs_conc_2": (
        gs_url("Sonniss.com - GDC 2016 - Game Audio Bundle/Levan Nadashvili - Soldier Footsteps/FS Concrete Soldier Crouch N05.wav"),
        "Sonniss GDC 2016", "Levan Nadashvili - Soldier Footsteps",
    ),
    "fs_k_conc_0": (gs_url("Kenney's Sound Pack/Impact Sounds/footstep_concrete_000.ogg"), "CC0 1.0", "Kenney Impact Sounds"),
    "fs_k_conc_1": (gs_url("Kenney's Sound Pack/Impact Sounds/footstep_concrete_001.ogg"), "CC0 1.0", "Kenney Impact Sounds"),
    "fs_k_conc_2": (gs_url("Kenney's Sound Pack/Impact Sounds/footstep_concrete_002.ogg"), "CC0 1.0", "Kenney Impact Sounds"),
    "fs_k_conc_3": (gs_url("Kenney's Sound Pack/Impact Sounds/footstep_concrete_003.ogg"), "CC0 1.0", "Kenney Impact Sounds"),
    # Metal & Grate (Tovusound boot on metal + Levan soldier metal + Studio 23 metal boots + metal stairs)
    "fs_metal_seq": (
        gs_url("Sonniss.com - GDC 2017 - Game Audio Bundle/Tovusound - Edward – Foleyart Collection Add-On Extended Footsteps/237_Foley_Footsteps_Metal_Boot_Walk_Normal_Close.wav"),
        "Sonniss GDC 2017", "Tovusound - Extended Footsteps",
    ),
    "fs_metal_1": (
        gs_url("Sonniss.com - GDC 2016 - Game Audio Bundle/Levan Nadashvili - Soldier Footsteps/FS Metal Soldier Walk N01.wav"),
        "Sonniss GDC 2016", "Levan Nadashvili - Soldier Footsteps",
    ),
    "fs_metal_2": (
        gs_url("Sonniss.com - GDC 2016 - Game Audio Bundle/Levan Nadashvili - Soldier Footsteps/FS Metal Soldier Walk N05.wav"),
        "Sonniss GDC 2016", "Levan Nadashvili - Soldier Footsteps",
    ),
    "fs_grate_seq": (
        gs_url("Sonniss.com - GDC 2018 - Game Audio Bundle/The Sound Pack Tree - Footstep Loops/1845 - Footsteps - Metal Stairs - Up - 110 fpm - Loop.wav"),
        "Sonniss GDC 2018", "The Sound Pack Tree - Footstep Loops",
    ),
    # Wood (Levan wood + RYK wooden floor + Kenney wood + wooden stairs)
    "fs_wood_1": (
        gs_url("Sonniss.com - GDC 2016 - Game Audio Bundle/Levan Nadashvili - Civilian Footsteps/FS Wood Civilian Crouch N03.wav"),
        "Sonniss GDC 2016", "Levan Nadashvili - Civilian Footsteps",
    ),
    "fs_wood_2": (
        gs_url("Sonniss.com - GDC 2016 - Game Audio Bundle/Levan Nadashvili - Civilian Footsteps/FS Wood Civilian Crouch N05.wav"),
        "Sonniss GDC 2016", "Levan Nadashvili - Civilian Footsteps",
    ),
    "fs_wood_seq": (
        gs_url("Sonniss.com - GDC 2021-2023 - Game Audio Bundle/RYK-Sounds - Footstep/wooden floor 1 loop.wav"),
        "Sonniss GDC 2021-2023", "RYK-Sounds - Footstep",
    ),
    "fs_k_wood_0": (gs_url("Kenney's Sound Pack/Impact Sounds/footstep_wood_000.ogg"), "CC0 1.0", "Kenney Impact Sounds"),
    "fs_k_wood_1": (gs_url("Kenney's Sound Pack/Impact Sounds/footstep_wood_001.ogg"), "CC0 1.0", "Kenney Impact Sounds"),
    "fs_k_wood_2": (gs_url("Kenney's Sound Pack/Impact Sounds/footstep_wood_002.ogg"), "CC0 1.0", "Kenney Impact Sounds"),
    # Dirt / Ground (Levan ground)
    "fs_dirt_1": (
        gs_url("Sonniss.com - GDC 2016 - Game Audio Bundle/Levan Nadashvili - Civilian Footsteps/FS Ground Civilian Walk N03.wav"),
        "Sonniss GDC 2016", "Levan Nadashvili - Civilian Footsteps",
    ),
    "fs_dirt_2": (
        gs_url("Sonniss.com - GDC 2016 - Game Audio Bundle/Levan Nadashvili - Civilian Footsteps/FS Ground Civilian Walk N05.wav"),
        "Sonniss GDC 2016", "Levan Nadashvili - Civilian Footsteps",
    ),
    # Grass (Tovusound grass + RYK grass + Kenney grass)
    "fs_grass_seq": (
        gs_url("Sonniss.com - GDC 2017 - Game Audio Bundle/Tovusound - Edward – Foleyart Collection Add-On Extended Footsteps/169_Foley_Footsteps_Grass_Sneaker_Walk_Fast_Run_Jog_Close.wav"),
        "Sonniss GDC 2017", "Tovusound - Extended Footsteps",
    ),
    "fs_grass_ryk": (
        gs_url("Sonniss.com - GDC 2021-2023 - Game Audio Bundle/RYK-Sounds - Footstep/grass 3 single step 3.wav"),
        "Sonniss GDC 2021-2023", "RYK-Sounds - Footstep",
    ),
    "fs_k_grass_0": (gs_url("Kenney's Sound Pack/Impact Sounds/footstep_grass_000.ogg"), "CC0 1.0", "Kenney Impact Sounds"),
    "fs_k_grass_1": (gs_url("Kenney's Sound Pack/Impact Sounds/footstep_grass_001.ogg"), "CC0 1.0", "Kenney Impact Sounds"),
    "fs_k_grass_2": (gs_url("Kenney's Sound Pack/Impact Sounds/footstep_grass_002.ogg"), "CC0 1.0", "Kenney Impact Sounds"),
    # Leaves / Hay (Sounds Visual leaves)
    "fs_leaves_seq": (
        gs_url("Sonniss.com - GDC 2018 - Game Audio Bundle/Sounds Visual - Footsteps on Leaves/FX3280 Walking Faster Leaves Foley Foosteps.wav"),
        "Sonniss GDC 2018", "Sounds Visual - Footsteps on Leaves",
    ),
    # Gravel / Debris (Studio 23 gravel + Tovusound rocks)
    "fs_gravel_seq": (
        gs_url("Sonniss.com - GDC 2019 - Game Audio Bundle/Studio 23 - Ultimate Footstep Collection/S23_SFX_Footsteps_Gravel_Loafers_Loops_Walk_Normal.wav"),
        "Sonniss GDC 2019", "Studio 23 - Ultimate Footstep Collection",
    ),
    # Snow (Bluezone snow footsteps + Kenney snow)
    "fs_snow_1": (
        gs_url("Sonniss.com - GDC 2020 - Game Audio Bundle/Bluezone - Snow Footsteps/Bluezone_BC0264_snow_footsteps_walk_013.wav"),
        "Sonniss GDC 2020", "Bluezone - Snow Footsteps",
    ),
    "fs_snow_2": (
        gs_url("Sonniss.com - GDC 2020 - Game Audio Bundle/Bluezone - Snow Footsteps/Bluezone_BC0264_snow_footsteps_walk_deep_008.wav"),
        "Sonniss GDC 2020", "Bluezone - Snow Footsteps",
    ),
    "fs_snow_3": (
        gs_url("Sonniss.com - GDC 2020 - Game Audio Bundle/Bluezone - Snow Footsteps/Bluezone_BC0264_snow_footsteps_run_004.wav"),
        "Sonniss GDC 2020", "Bluezone - Snow Footsteps",
    ),
    "fs_k_snow_0": (gs_url("Kenney's Sound Pack/Impact Sounds/footstep_snow_000.ogg"), "CC0 1.0", "Kenney Impact Sounds"),
    "fs_k_snow_1": (gs_url("Kenney's Sound Pack/Impact Sounds/footstep_snow_001.ogg"), "CC0 1.0", "Kenney Impact Sounds"),
    # Wet / Mud & Water puddle
    "fs_wet_1": (lav_url("100-cc0-sfx-2/sfx100v2_footstep_wet_01.ogg"), "CC0 1.0", "100-CC0-SFX-2 (lavenderdotpet)"),
    "fs_wet_2": (lav_url("100-cc0-sfx-2/sfx100v2_footstep_wet_02.ogg"), "CC0 1.0", "100-CC0-SFX-2 (lavenderdotpet)"),
    "fs_wet_3": (lav_url("100-cc0-sfx-2/sfx100v2_footstep_wet_03.ogg"), "CC0 1.0", "100-CC0-SFX-2 (lavenderdotpet)"),
    "fs_mud_seq": (
        gs_url("Sonniss.com - GDC 2021-2023 - Game Audio Bundle/RYK-Sounds - Footstep/mud 1 loop.wav"),
        "Sonniss GDC 2021-2023", "RYK-Sounds - Footstep",
    ),
    "fs_water_seq": (
        gs_url("Sonniss.com - GDC 2020 - Game Audio Bundle/Wav Junction Sound Effects - Footsteps/0014_Footsteps_water_puddle_single_splashes.wav"),
        "Sonniss GDC 2020", "Wav Junction - Footsteps",
    ),
    # Carpet (Kenney carpet)
    "fs_k_carp_0": (gs_url("Kenney's Sound Pack/Impact Sounds/footstep_carpet_000.ogg"), "CC0 1.0", "Kenney Impact Sounds"),
    "fs_k_carp_1": (gs_url("Kenney's Sound Pack/Impact Sounds/footstep_carpet_001.ogg"), "CC0 1.0", "Kenney Impact Sounds"),
    "fs_k_carp_2": (gs_url("Kenney's Sound Pack/Impact Sounds/footstep_carpet_002.ogg"), "CC0 1.0", "Kenney Impact Sounds"),
    # Tile / Marble (Kenney RPG hard boot steps)
    "fs_rpg_0": (gs_url("Kenney's Sound Pack/RPG Audio/footstep00.ogg"), "CC0 1.0", "Kenney RPG Audio"),
    "fs_rpg_1": (gs_url("Kenney's Sound Pack/RPG Audio/footstep01.ogg"), "CC0 1.0", "Kenney RPG Audio"),
    "fs_rpg_2": (gs_url("Kenney's Sound Pack/RPG Audio/footstep02.ogg"), "CC0 1.0", "Kenney RPG Audio"),
    "fs_rpg_5": (gs_url("Kenney's Sound Pack/RPG Audio/footstep05.ogg"), "CC0 1.0", "Kenney RPG Audio"),

    # === WEAPONS & RELOADS ===
    "gun_hk416": (
        gs_url("Sonniss.com - GDC 2016 - Game Audio Bundle/Audiobeast - The London Warehouse Firearms Library/Audiobeast_Small_Room_H&K_416_5.56_Assault_Rifle_05m_LS5_001_Single_Shot_x1.wav"),
        "Sonniss GDC 2016", "Audiobeast - London Warehouse Firearms",
    ),
    "gun_m1911_x6": (
        gs_url("Sonniss.com - GDC 2016 - Game Audio Bundle/Audiobeast - The London Warehouse Firearms Library/Audiobeast_Large_Warehouse_Colt_M1911_.45_ACP_Pistol_10m_MKH8040_Pair_001_Single_Shot_x6.wav"),
        "Sonniss GDC 2016", "Audiobeast - London Warehouse Firearms",
    ),
    "gun_rem870_x8": (
        gs_url("Sonniss.com - GDC 2016 - Game Audio Bundle/Audiobeast - The London Warehouse Firearms Library/Audiobeast_Medium_Warehouse_Remington_870_12g_Pump_Action_Shotgun_10m_U87_001_Single_Shot_x8.wav"),
        "Sonniss GDC 2016", "Audiobeast - London Warehouse Firearms",
    ),
    "gun_shotgun_slug": (
        gs_url("Sonniss.com - GDC 2016 - Game Audio Bundle/TS Sound - 12 Gauge Shotgun/Shotgun_Fire_Slug_01.wav"),
        "Sonniss GDC 2016", "TS Sound - 12 Gauge Shotgun",
    ),
    "gun_shotgun_wj": (
        gs_url("Sonniss.com - GDC 2020 - Game Audio Bundle/Wav Junction Sound Effects - Shotguns/0003_Shotgun_Fire_3.wav"),
        "Sonniss GDC 2020", "Wav Junction - Shotguns",
    ),
    "gun_shotgun_pump": (
        gs_url("Sonniss.com - GDC 2016 - Game Audio Bundle/TS Sound - 12 Gauge Shotgun/Shotgun_Quick Pump_01.wav"),
        "Sonniss GDC 2016", "TS Sound - 12 Gauge Shotgun",
    ),
    "gun_shell_load": (
        gs_url("Sonniss.com - GDC 2016 - Game Audio Bundle/TS Sound - 12 Gauge Shotgun/Shell Load_Round Eject.wav"),
        "Sonniss GDC 2016", "TS Sound - 12 Gauge Shotgun",
    ),
    "gun_safety": (
        gs_url("Sonniss.com - GDC 2020 - Game Audio Bundle/Wav Junction Sound Effects - Shotguns/0023_Shotgun_Safety_Switch_On_Off_2.wav"),
        "Sonniss GDC 2020", "Wav Junction - Shotguns",
    ),
    "gun_sniper": (
        gs_url("Sonniss.com - GDC 2017 - Game Audio Bundle/Gamemaster Audio -  Gun Sound Pack/gun_rifle_sniper_shot_01.wav"),
        "Sonniss GDC 2017", "Gamemaster Audio - Gun Sound Pack",
    ),
    "gun_mosin_fire": (
        gs_url("Sonniss.com - GDC 2020 - Game Audio Bundle/Pole Position - Mosin-Nagant M38 bolt-action rifle/M38, Firing, t2, BP4027.wav"),
        "Sonniss GDC 2020", "Pole Position - Mosin-Nagant M38",
    ),
    "gun_mosin_handle": (
        gs_url("Sonniss.com - GDC 2020 - Game Audio Bundle/Pole Position - Mosin-Nagant M38 bolt-action rifle/M38, Handling, Various, t2, 1m, Above, Right, MKH8060.wav"),
        "Sonniss GDC 2020", "Pole Position - Mosin-Nagant M38",
    ),
    "gun_pistol": (
        gs_url("Sonniss.com - GDC 2017 - Game Audio Bundle/Gamemaster Audio -  Gun Sound Pack/gun_revolver_pistol_shot_04.wav"),
        "Sonniss GDC 2017", "Gamemaster Audio - Gun Sound Pack",
    ),
    "gun_silenced": (
        gs_url("Sonniss.com - GDC 2018 - Game Audio Bundle/Gamemaster Audio - Silenced Gun Sounds/gun_pistol_shot_silenced_04.wav"),
        "Sonniss GDC 2018", "Gamemaster Audio - Silenced Gun Sounds",
    ),
    "gun_enfield_x5": (
        gs_url("Sonniss.com - GDC 2016 - Game Audio Bundle/Pole Position Production - Enfield L85 Rifle 5.56mm/Enfield_L85_rifle_5.56mm_1m_left_off_axis_MKH416_clean_Five_shots_x_1.wav"),
        "Sonniss GDC 2016", "Pole Position - Enfield L85",
    ),
    "gun_ak4_corridor": (
        gs_url("Sonniss.com - GDC 2018 - Game Audio Bundle/Pole Position - The Indoor Gun Acoustics Library/AK4_long_corridor_single_shots_blanks_behind_gun_in_corner_M10.wav"),
        "Sonniss GDC 2018", "Pole Position - Indoor Gun Acoustics",
    ),
    "gun_ak5_far": (
        gs_url("Sonniss.com - GDC 2018 - Game Audio Bundle/Pole Position - The Outdoor Gun Acoustics Library/AK5_valley_field_forest_50m_behind_gun_off_axis_behind_buildings_M10.wav"),
        "Sonniss GDC 2018", "Pole Position - Outdoor Gun Acoustics",
    ),
    "gun_browning_x3": (
        gs_url("Sonniss.com - GDC 2016 - Game Audio Bundle/Pole Position Production - M1919A4 Browning Machine Gun .30cal/M1919A4_Browning_Machine_Gun_.30cal_5m_behind_ORTF_blanks_Triple_shots_x_1.wav"),
        "Sonniss GDC 2016", "Pole Position - M1919A4 Browning",
    ),
    "gun_cock": (
        gs_url("Sonniss.com - GDC 2017 - Game Audio Bundle/Gamemaster Audio -  Gun Sound Pack/gun_semi_auto_rifle_cock_02.wav"),
        "Sonniss GDC 2017", "Gamemaster Audio - Gun Sound Pack",
    ),
    "gun_reload_g36": (
        gs_url("Sonniss.com - GDC 2016 - Game Audio Bundle/Pole Position Production - Various Gun Foley & Handling/Heckler_&_Koch_G36C_5.56mm_foley_close_up_MKH60_mag_in_&_out.wav"),
        "Sonniss GDC 2016", "Pole Position - Gun Foley & Handling",
    ),
    "gun_dryfire": (
        gs_url("Sonniss.com - GDC 2016 - Game Audio Bundle/Pole Position Production - Various Gun Foley & Handling/Steyr_TMP_9mm_foley_distant_MKH418S_S_cocking_&_dry_fire.wav"),
        "Sonniss GDC 2016", "Pole Position - Gun Foley & Handling",
    ),
    "gun_ar15_charge": (
        gs_url("Sonniss.com - GDC 2015 - Game Audio Bundle/Coll Anderson - Guns/EFX INT AR-15 M4 Charging Handle With Mag 01_A.wav"),
        "Sonniss GDC 2015", "Coll Anderson - Guns",
    ),
    "gun_casing": (
        gs_url("Sonniss.com - GDC 2018 - Game Audio Bundle/Gamemaster Audio - Silenced Gun Sounds/bullet_shell_bounce_wood2_05.wav"),
        "Sonniss GDC 2018", "Gamemaster Audio - Silenced Gun Sounds",
    ),
    "gun_flyby_1": (
        gs_url("Sonniss.com - GDC 2017 - Game Audio Bundle/Gamemaster Audio -  Bullet Impact Sounds/bullet_flyby_fast_05.wav"),
        "Sonniss GDC 2017", "Gamemaster Audio - Bullet Impact Sounds",
    ),
    "gun_flyby_2": (
        gs_url("Sonniss.com - GDC 2018 - Game Audio Bundle/Gamemaster Audio - Guns, Bullets and Explosions/bullet_flyby_fast_06.wav"),
        "Sonniss GDC 2018", "Gamemaster Audio - Guns, Bullets & Explosions",
    ),
    "gun_smoke_gl": (
        gs_url("Sonniss.com - GDC 2021-2023 - Game Audio Bundle/BluezoneCorp - Detonation - Explosion/Bluezone_BC0277_weapon_smoke_grenade_launcher_003.wav"),
        "Sonniss GDC 2021-2023", "BluezoneCorp - Detonation Explosion",
    ),

    # === IMPACTS, GORE, EXPLOSIONS & DESTRUCTION ===
    "imp_concrete": (
        gs_url("Sonniss.com - GDC 2017 - Game Audio Bundle/Gamemaster Audio -  Bullet Impact Sounds/bullet_impact_concrete_brick_01.wav"),
        "Sonniss GDC 2017", "Gamemaster Audio - Bullet Impact Sounds",
    ),
    "imp_body": (
        gs_url("Sonniss.com - GDC 2017 - Game Audio Bundle/Gamemaster Audio -  Bullet Impact Sounds/bullet_impact_body_thump_02.wav"),
        "Sonniss GDC 2017", "Gamemaster Audio - Bullet Impact Sounds",
    ),
    "imp_metal": (
        gs_url("Sonniss.com - GDC 2017 - Game Audio Bundle/Gamemaster Audio -  Bullet Impact Sounds/bullet_impact_metal_heavy_08.wav"),
        "Sonniss GDC 2017", "Gamemaster Audio - Bullet Impact Sounds",
    ),
    "imp_bullet_og": (
        gs_url("Sonniss.com - GDC 2018 - Game Audio Bundle/Olivier Girardot - Guns & Explosions/Bullet Impact 22.wav"),
        "Sonniss GDC 2018", "Olivier Girardot - Guns & Explosions",
    ),
    "gore_punch": (
        gs_url("Sonniss.com - GDC 2015 - Game Audio Bundle/Coll Anderson - Gore/EFX SD GORE Punch 02 B.M.wav"),
        "Sonniss GDC 2015", "Coll Anderson - Gore",
    ),
    "gore_snap": (
        gs_url("Sonniss.com - GDC 2015 - Game Audio Bundle/Coll Anderson - Gore/EFX SD GORE Snap 05 C.M.wav"),
        "Sonniss GDC 2015", "Coll Anderson - Gore",
    ),
    "gore_crunch": (
        gs_url("Sonniss.com - GDC 2021-2023 - Game Audio Bundle/344 Audio - Flesh, Bones & Gore/Heavy Body Crunch 02.wav"),
        "Sonniss GDC 2021-2023", "344 Audio - Flesh, Bones & Gore",
    ),
    "explo_urban": (
        gs_url("Sonniss.com - GDC 2021-2023 - Game Audio Bundle/BluezoneCorp - Detonation - Explosion/Bluezone_BC0277_explosion_urban_004_02.wav"),
        "Sonniss GDC 2021-2023", "BluezoneCorp - Detonation Explosion",
    ),
    "explo_mortar": (
        gs_url("Sonniss.com - GDC 2021-2023 - Game Audio Bundle/BluezoneCorp - Detonation - Explosion/Bluezone_BC0277_explosion_mortar_002_01.wav"),
        "Sonniss GDC 2021-2023", "BluezoneCorp - Detonation Explosion",
    ),
    "explo_large": (
        gs_url("Sonniss.com - GDC 2018 - Game Audio Bundle/Gamemaster Audio - Guns, Bullets and Explosions/explosion_large_07.wav"),
        "Sonniss GDC 2018", "Gamemaster Audio - Guns, Bullets & Explosions",
    ),
    "explo_og": (
        gs_url("Sonniss.com - GDC 2018 - Game Audio Bundle/Olivier Girardot - Guns & Explosions/Explosion 8.wav"),
        "Sonniss GDC 2018", "Olivier Girardot - Guns & Explosions",
    ),
    "fire_ignite": (
        gs_url("Sonniss.com - GDC 2018 - Game Audio Bundle/Gregor Quendel – Designed Fire/Designed Fire - Impacts - Large, ignition 03.wav"),
        "Sonniss GDC 2018", "Gregor Quendel - Designed Fire",
    ),
    "fire_whoosh": (
        gs_url("Sonniss.com - GDC 2018 - Game Audio Bundle/Gregor Quendel – Designed Fire/Designed Fire - Swooshes - Burst, evolving 34.wav"),
        "Sonniss GDC 2018", "Gregor Quendel - Designed Fire",
    ),
    "glass_pane": (
        gs_url("Sonniss.com - GDC 2015 - Game Audio Bundle/Soundopolis - Glass Smash Full/Glass_Break_Pane_702T_Fienup_005.wav"),
        "Sonniss GDC 2015", "Soundopolis - Glass Smash",
    ),
    "glass_bottle": (
        gs_url("Sonniss.com - GDC 2015 - Game Audio Bundle/Soundopolis - Glass Smash Full/Glass_Break_BeerBottle_702T_Fienup_002.wav"),
        "Sonniss GDC 2015", "Soundopolis - Glass Smash",
    ),
    "car_crash": (
        gs_url("Sonniss.com - GDC 2015 - Game Audio Bundle/Coll Anderson - Car Destruction/EFX EXT Car Impacts and Scrapes 19 A.wav"),
        "Sonniss GDC 2015", "Coll Anderson - Car Destruction",
    ),
    "metal_smash": (
        gs_url("Sonniss.com - GDC 2015 - Game Audio Bundle/Coll Anderson - Car Destruction/EFX EXT Metal Impact Smash Move 07 B.M.wav"),
        "Sonniss GDC 2015", "Coll Anderson - Car Destruction",
    ),
    "metal_plate": (
        gs_url("Sonniss.com - GDC 2019 - Game Audio Bundle/BlueZone - Heavy Metal Impact Sound Effects/Bluezone_BC0251_heavy_metal_impact_metal_plate_medium.wav"),
        "Sonniss GDC 2019", "BlueZone - Heavy Metal Impact",
    ),
    "metal_barrel": (
        gs_url("Sonniss.com - GDC 2019 - Game Audio Bundle/BlueZone - Heavy Metal Impact Sound Effects/Bluezone_BC0251_heavy_metal_impact_steel_barrel_01.wav"),
        "Sonniss GDC 2019", "BlueZone - Heavy Metal Impact",
    ),
    "metal_factory_door": (
        gs_url("Sonniss.com - GDC 2019 - Game Audio Bundle/BlueZone - Heavy Metal Impact Sound Effects/Bluezone_BC0251_heavy_metal_impact_factory_door_vibrating_02_03.wav"),
        "Sonniss GDC 2019", "BlueZone - Heavy Metal Impact",
    ),
    "wood_crack": (
        gs_url("Sonniss.com - GDC 2017 - Game Audio Bundle/Double Trouble Audio - Wood Impacts and Debris/Impacts Soft - Short, Crack.wav"),
        "Sonniss GDC 2017", "Double Trouble Audio - Wood Impacts",
    ),
    "wood_plank": (
        gs_url("Sonniss.com - GDC 2017 - Game Audio Bundle/Double Trouble Audio - Wood Impacts and Debris/Drop Soft - Single Plank, Drop 02.wav"),
        "Sonniss GDC 2017", "Double Trouble Audio - Wood Impacts",
    ),
    "wood_debris": (
        gs_url("Sonniss.com - GDC 2017 - Game Audio Bundle/Double Trouble Audio - Wood Impacts and Debris/Rustles - Pile, Debris 22.wav"),
        "Sonniss GDC 2017", "Double Trouble Audio - Wood Impacts",
    ),

    # === DOORS, RADIO, PHONE, ALARMS, FOLEY, UI ===
    "door_open": (
        gs_url("Sonniss.com - GDC 2016 - Game Audio Bundle/3maze -  Doors, Locks and Drawers/door_open_004.wav"),
        "Sonniss GDC 2016", "3maze - Doors, Locks & Drawers",
    ),
    "door_creak": (
        gs_url("Sonniss.com - GDC 2016 - Game Audio Bundle/3maze -  Doors, Locks and Drawers/squeaky_closet_door_open_001.wav"),
        "Sonniss GDC 2016", "3maze - Doors, Locks & Drawers",
    ),
    "door_close": (
        gs_url("Sonniss.com - GDC 2016 - Game Audio Bundle/3maze -  Doors, Locks and Drawers/door_close_003.wav"),
        "Sonniss GDC 2016", "3maze - Doors, Locks & Drawers",
    ),
    "metal_gate": (
        gs_url("Sonniss.com - GDC 2021-2023 - Game Audio Bundle/Justsoundeffects - Metal Movements/DOORMetl_Big Metal Gate Open Close 03_JSE_MM_Mono.wav"),
        "Sonniss GDC 2021-2023", "Justsoundeffects - Metal Movements",
    ),
    "metal_rattle": (
        gs_url("Sonniss.com - GDC 2021-2023 - Game Audio Bundle/Justsoundeffects - Metal Movements/METLMvmt_Metal Rattle 11_JSE_MM_Mono.wav"),
        "Sonniss GDC 2021-2023", "Justsoundeffects - Metal Movements",
    ),
    "metal_squeal": (
        gs_url("Sonniss.com - GDC 2021-2023 - Game Audio Bundle/Justsoundeffects - Metal Movements/METLFric_Metal Squeal 02_JSE_MM_Stereo.wav"),
        "Sonniss GDC 2021-2023", "Justsoundeffects - Metal Movements",
    ),
    "cb_static_1": (
        gs_url("Sonniss.com - GDC 2015 - Game Audio Bundle/Soundopolis - CB Radio/CB Radio_Freq 06_Static_Fienup_001.wav"),
        "Sonniss GDC 2015", "Soundopolis - CB Radio",
    ),
    "cb_start": (
        gs_url("Sonniss.com - GDC 2015 - Game Audio Bundle/Soundopolis - CB Radio/CB Radio_Starting Up_Fienup_001.wav"),
        "Sonniss GDC 2015", "Soundopolis - CB Radio",
    ),
    "phone_ring": (
        gs_url("Sonniss.com - GDC 2017 - Game Audio Bundle/RedSonic - Analogue Rotary Telephone/analogue_rotary_dial_telephone_ring_uk_25hz_418s.wav"),
        "Sonniss GDC 2017", "RedSonic - Analogue Rotary Telephone",
    ),
    "phone_putdown": (
        gs_url("Sonniss.com - GDC 2017 - Game Audio Bundle/RedSonic - Analogue Rotary Telephone/analogue_rotary_dial_telephone_put_down_holding_reciever_418s.wav"),
        "Sonniss GDC 2017", "RedSonic - Analogue Rotary Telephone",
    ),
    "alarm_siren": (
        gs_url("Sonniss.com - GDC 2016 - Game Audio Bundle/ShapingWaves -  ALARMS/SW011_Alarms_Siren_High-Pitch_Constant-Tone_High-Rate_8.wav"),
        "Sonniss GDC 2016", "ShapingWaves - Alarms",
    ),
    "ui_click": (gs_url("Kenney's Sound Pack/Interface Sounds/click_002.ogg"), "CC0 1.0", "Kenney Interface Sounds"),
    "ui_hover": (gs_url("Kenney's Sound Pack/Interface Sounds/tick_001.ogg"), "CC0 1.0", "Kenney Interface Sounds"),
    "ui_switch": (gs_url("Kenney's Sound Pack/Interface Sounds/switch_004.ogg"), "CC0 1.0", "Kenney Interface Sounds"),
    "ui_btn_real": (
        gs_url("Sonniss.com - GDC 2020 - Game Audio Bundle/Bart Kamski - Clicks & Switches/Button_Press-007.wav"),
        "Sonniss GDC 2020", "Bart Kamski - Clicks & Switches",
    ),
    "ui_wall_sw": (
        gs_url("Sonniss.com - GDC 2020 - Game Audio Bundle/Bart Kamski - Clicks & Switches/Wall_Light_Double_Switch_Off-004.wav"),
        "Sonniss GDC 2020", "Bart Kamski - Clicks & Switches",
    ),
    "rpg_book_flip1": (gs_url("Kenney's Sound Pack/RPG Audio/bookFlip1.ogg"), "CC0 1.0", "Kenney RPG Audio"),
    "rpg_book_flip2": (gs_url("Kenney's Sound Pack/RPG Audio/bookFlip2.ogg"), "CC0 1.0", "Kenney RPG Audio"),
    "rpg_book_close": (gs_url("Kenney's Sound Pack/RPG Audio/bookClose.ogg"), "CC0 1.0", "Kenney RPG Audio"),
    "rpg_cloth1": (gs_url("Kenney's Sound Pack/RPG Audio/cloth1.ogg"), "CC0 1.0", "Kenney RPG Audio"),
    "rpg_cloth2": (gs_url("Kenney's Sound Pack/RPG Audio/cloth2.ogg"), "CC0 1.0", "Kenney RPG Audio"),
    "rpg_latch": (gs_url("Kenney's Sound Pack/RPG Audio/metalLatch.ogg"), "CC0 1.0", "Kenney RPG Audio"),
    "rpg_gear": (
        gs_url("Sonniss.com - GDC 2018 - Game Audio Bundle/Gamemaster Audio - Footstep and Foley Sounds/foley_sports_bag_grab_pickup_catch_04.wav"),
        "Sonniss GDC 2018", "Gamemaster Audio - Footstep & Foley",
    ),
    "water_drip": (gs_url("Kenney's Sound Pack/Foley Sounds/Water/drip1.ogg"), "CC0 1.0", "Kenney Foley Sounds"),
    "water_splash": (
        gs_url("Sonniss.com - GDC 2015 - Game Audio Bundle/Soundopolis - Water 01/Splash_Dive_Fienup_002.wav"),
        "Sonniss GDC 2015", "Soundopolis - Water 01",
    ),
    "bell_toll": (lav_url("100-CC0-SFX/bell_01.ogg"), "CC0 1.0", "100-CC0-SFX (lavenderdotpet)"),
    "pig_squeal": (
        gs_url("Sonniss.com - GDC 2015 - Game Audio Bundle/Coll Anderson - Pig/EFX SD Pig 07 Squeal 08.wav"),
        "Sonniss GDC 2015", "Coll Anderson - Pig",
    ),
    "bird_call": (
        gs_url("Sonniss.com - GDC 2021-2023 - Game Audio Bundle/Sonic Bat - A Handful Of Birds/SBahob_Serinus Canaria Domesticus Singing 013.wav"),
        "Sonniss GDC 2021-2023", "Sonic Bat - A Handful Of Birds",
    ),
    "imp_k_punch": (gs_url("Kenney's Sound Pack/Impact Sounds/impactPunch_heavy_001.ogg"), "CC0 1.0", "Kenney Impact Sounds"),
    "imp_k_soft": (gs_url("Kenney's Sound Pack/Impact Sounds/impactSoft_heavy_001.ogg"), "CC0 1.0", "Kenney Impact Sounds"),
    "imp_k_metal_1": (gs_url("Kenney's Sound Pack/Impact Sounds/impactMetal_light_001.ogg"), "CC0 1.0", "Kenney Impact Sounds"),
    "imp_k_metal_2": (gs_url("Kenney's Sound Pack/Impact Sounds/impactMetal_medium_001.ogg"), "CC0 1.0", "Kenney Impact Sounds"),
    "imp_k_wood": (gs_url("Kenney's Sound Pack/Impact Sounds/impactWood_heavy_002.ogg"), "CC0 1.0", "Kenney Impact Sounds"),

    # === VEHICLES & AMBIENCE LOOPS ===
    "amb_rain": (
        gs_url("Sonniss.com - GDC 2021-2023 - Game Audio Bundle/InspectorJ - Essentials 06 Rain/RAINConc_InsJ_Ambience_Rain_Moderate_03_LOOP.wav"),
        "Sonniss GDC 2021-2023", "InspectorJ - Essentials 06 Rain",
    ),
    "amb_rain_in": (
        gs_url("Sonniss.com - GDC 2021-2023 - Game Audio Bundle/toneglowlibraries - Wind and Rain Interior/Rain, Interior, Garage, Rainfall, Pour, Metal roof.wav"),
        "Sonniss GDC 2021-2023", "toneglowlibraries - Wind & Rain Interior",
    ),
    "amb_wind": (
        gs_url("Sonniss.com - GDC 2015 - Game Audio Bundle/Soundopolis - Natures Fury_Wind_01/Wind_Heavy_Fienup_001.wav"),
        "Sonniss GDC 2015", "Soundopolis - Natures Fury Wind",
    ),
    "amb_wind_forest": (
        gs_url("Sonniss.com - GDC 2015 - Game Audio Bundle/Soundopolis - Natures Fury_Wind_01/Wind_Forest_Fienup_001.wav"),
        "Sonniss GDC 2015", "Soundopolis - Natures Fury Wind",
    ),
    "veh_heli_onboard": (
        gs_url("Sonniss.com - GDC 2020 - Game Audio Bundle/Pole Position - Bell 206L-3 Longranger III 1983/Bell_206_t4_Onbrd_Fly_Steady_Wide_AB_Passenger_Seat_MKH8020.wav"),
        "Sonniss GDC 2020", "Pole Position - Bell 206L-3 Helicopter",
    ),
    "veh_heli_ext": (
        gs_url("Sonniss.com - GDC 2020 - Game Audio Bundle/Pole Position - Bell 206L-3 Longranger III 1983/Bell_206_t5_Ext_Idle_Take_Off_Away_Left_MKH8060.wav"),
        "Sonniss GDC 2020", "Pole Position - Bell 206L-3 Helicopter",
    ),
    "veh_train_freight": (
        gs_url("Sonniss.com - GDC 2015 - Game Audio Bundle/Detunized - PassingTrains/freight_train_close_01_mics_on_rails.wav"),
        "Sonniss GDC 2015", "Detunized - PassingTrains",
    ),
    "veh_tractor": (
        gs_url("Sonniss.com - GDC 2021-2023 - Game Audio Bundle/Dramatic Cat - Eicher Tiger II - 1962 EM235 Tractor/VEHFarm_Eicher Tiger II ONBOARD Driving Sequence Startup Idle Various Constant RPMs Rev Up And Down Shutoff EXHAUST_DRCA_EICH_Kmr81i.wav"),
        "Sonniss GDC 2021-2023", "Dramatic Cat - 1962 Eicher Tractor",
    ),

    # === CC0 GAP FILLERS & TACTICAL UPGRADES (lavenderdotpet CC0) ===
    "cc0_wood_break_1": (lav_url("100-CC0-wood-metal-SFX/wood_breaking_01.ogg"), "CC0 1.0", "100-CC0-Wood-Metal-SFX (lavenderdotpet)"),
    "cc0_wood_slam_1": (lav_url("100-CC0-wood-metal-SFX/wood_slam_01.ogg"), "CC0 1.0", "100-CC0-Wood-Metal-SFX (lavenderdotpet)"),
    "cc0_metal_slam_1": (lav_url("100-CC0-wood-metal-SFX/metal_slam_01.ogg"), "CC0 1.0", "100-CC0-Wood-Metal-SFX (lavenderdotpet)"),
    "cc0_lock_open": (lav_url("100-CC0-wood-metal-SFX/lock_open_01.ogg"), "CC0 1.0", "100-CC0-Wood-Metal-SFX (lavenderdotpet)"),
    "cc0_ratchet": (lav_url("bb - Smol Mechanisms (May 2021)/Ratchet Harsh 1.wav"), "CC0 1.0", "Smol Mechanisms (CC0)"),
    "cc0_btn_mech": (lav_url("bb - Smol Mechanisms (May 2021)/Click Button 1.wav"), "CC0 1.0", "Smol Mechanisms (CC0)"),
    "cc0_air_swing": (lav_url("100-cc0-sfx-2/sfx100v2_air_01.ogg"), "CC0 1.0", "100-CC0-SFX-2 (lavenderdotpet)"),
    "cc0_body_fall": (lav_url("75-cc0-breaking-falling-hit-sfx/bfh1_falling_01.ogg"), "CC0 1.0", "75-CC0-Breaking-Falling-Hit (lavenderdotpet)"),
    "cc0_hit_heavy": (lav_url("75-cc0-breaking-falling-hit-sfx/bfh1_hit_01.ogg"), "CC0 1.0", "75-CC0-Breaking-Falling-Hit (lavenderdotpet)"),
    "cc0_alarm_low": (lav_url("30-cc0-sfx-loops/alarm_01.ogg"), "CC0 1.0", "30-CC0-SFX-Loops (lavenderdotpet)"),
    "cc0_water_pour": (lav_url("30-cc0-sfx-loops/water_flowing.ogg"), "CC0 1.0", "30-CC0-SFX-Loops (lavenderdotpet)"),
    "cc0_gen_loop": (lav_url("30-cc0-sfx-loops/machine_02.ogg"), "CC0 1.0", "30-CC0-SFX-Loops (lavenderdotpet)"),
    "cc0_term_beep": (lav_url("50-cc0-sci-fi-sfx/terminal_01.ogg"), "CC0 1.0", "50-CC0-Sci-Fi-SFX (lavenderdotpet)"),
    "cc0_em_monitor": (lav_url("Micro Pack - NazdyNate - Electromagnetic Sounds/NazdyNate - Computer Monitor 1.wav"), "CC0 1.0", "NazdyNate Electromagnetic (CC0)"),
    "cc0_em_room": (lav_url("Micro Pack - NazdyNate - Electromagnetic Sounds/NazdyNate - EM Room Noise 1.wav"), "CC0 1.0", "NazdyNate Electromagnetic (CC0)"),
}


def download_one(key):
    url, _lic, _pack = SOURCES[key]
    ext = os.path.splitext(urllib.parse.urlparse(url).path)[1] or ".wav"
    dst = os.path.join(CACHE_DIR, f"{key}{ext}")
    if os.path.exists(dst) and os.path.getsize(dst) > 500:
        return key, dst, None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "CallOfAcaristan-SFX-Fetch/1.0"})
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = resp.read()
        tmp = dst + ".part"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, dst)
        return key, dst, None
    except Exception as e:
        return key, None, str(e)


def decode_pcm(path):
    """Decode any audio file to float64 stereo array at OUT_RATE using ffmpeg."""
    cmd = [
        FFMPEG, "-v", "error", "-i", path,
        "-ac", "2", "-ar", str(OUT_RATE), "-f", "s16le", "-acodec", "pcm_s16le", "pipe:1",
    ]
    raw = subprocess.check_output(cmd)
    arr = np.frombuffer(raw, dtype="<i2").astype(np.float64).reshape(-1, 2) / 32768.0
    return arr


def encode_ogg(arr, out_path, q="5"):
    """Encode float64 stereo array [-1, 1] at OUT_RATE to OGG Vorbis."""
    arr = np.clip(arr, -0.98, 0.98)
    pcm = np.rint(arr * 32767.0).astype("<i2").tobytes()
    cmd = [
        FFMPEG, "-v", "error", "-y",
        "-f", "s16le", "-ar", str(OUT_RATE), "-ac", "2", "-i", "pipe:0",
        "-c:a", "libvorbis", "-q:a", str(q), out_path,
    ]
    subprocess.run(cmd, input=pcm, check=True)


def trim_silence(arr, thresh_db=-18.0, pre_ms=3.0, max_dur=None, tail_fade_s=0.05):
    """Anchor tightly to the main transient (no pre-click lag!), trim trailing silence, cap max_dur."""
    mono = np.max(np.abs(arr), axis=1)
    pk = float(np.max(mono)) if len(mono) else 0.0
    if pk <= 1e-6:
        return arr
    # Find main onset >= thresh_db relative to peak so quiet handling noises don't add lag
    thr = pk * (10.0 ** (thresh_db / 20.0))
    idx = np.flatnonzero(mono >= thr)
    if len(idx) == 0:
        return arr
    main_i = int(idx[0])
    # Walk back at most 22ms to catch the true natural rise of the attack
    lookback = max(0, main_i - int(OUT_RATE * 0.022))
    rise_thr = pk * (10.0 ** (-30.0 / 20.0))
    sub_idx = np.flatnonzero(mono[lookback:main_i + 1] >= rise_thr)
    anchor = lookback + int(sub_idx[0]) if len(sub_idx) else main_i
    start = max(0, anchor - int(OUT_RATE * pre_ms / 1000.0))
    # Trim trailing dead silence
    end_thr = pk * (10.0 ** (-50.0 / 20.0))
    idx_e = np.flatnonzero(mono >= end_thr)
    end = min(len(arr), int(idx_e[-1]) + int(OUT_RATE * 0.03)) if len(idx_e) else len(arr)
    if end <= start + int(OUT_RATE * 0.015):
        end = min(len(arr), start + int(OUT_RATE * (max_dur or 0.25)))
    out = arr[start:end].copy()
    if max_dur is not None:
        cap = int(OUT_RATE * max_dur)
        if len(out) > cap:
            out = out[:cap].copy()
            fade = min(len(out) // 3, int(OUT_RATE * max(0.03, tail_fade_s)))
            if fade > 1:
                out[-fade:] *= np.linspace(1.0, 0.0, fade)[:, None]
    # Anti-click micro fades
    fi = min(len(out) // 8, int(OUT_RATE * 0.002))
    fo = min(len(out) // 6, int(OUT_RATE * 0.014))
    if fi > 1:
        out[:fi] *= np.linspace(0.0, 1.0, fi)[:, None]
    if fo > 1:
        out[-fo:] *= np.linspace(1.0, 0.0, fo)[:, None]
    return out


def extract_at(arr, t_s, dur_s, pre_ms=3.0, fade_out_s=0.08, anchor_window_s=0.12):
    """Extract a single clean transient right at timestamp ``t_s`` (seconds) with zero lag."""
    sr = OUT_RATE
    s_search = max(0, int((t_s - 0.03) * sr))
    e_search = min(len(arr), int((t_s + anchor_window_s) * sr))
    if e_search <= s_search + 16:
        return trim_silence(arr, max_dur=dur_s)
    local = np.max(np.abs(arr[s_search:e_search]), axis=1)
    lpk = float(np.max(local))
    if lpk <= 1e-6:
        start = s_search
    else:
        hit = np.flatnonzero(local >= lpk * 0.22)
        anchor = s_search + (int(hit[0]) if len(hit) else 0)
        start = max(0, anchor - int(pre_ms / 1000.0 * sr))
    end = min(len(arr), start + int(dur_s * sr))
    out = arr[start:end].copy()
    fi = min(len(out) // 8, int(sr * 0.002))
    fo = min(len(out) // 3, int(sr * fade_out_s))
    if fi > 1:
        out[:fi] *= np.linspace(0.0, 1.0, fi)[:, None]
    if fo > 1:
        out[-fo:] *= np.linspace(1.0, 0.0, fo)[:, None]
    return out


def mix_layers(layers, dur_s=None):
    """Mix ``[(arr, offset_s, gain), ...]`` into one stereo buffer."""
    sr = OUT_RATE
    end_n = max(int(off * sr) + len(a) for a, off, _g in layers)
    if dur_s is not None:
        end_n = max(end_n, int(dur_s * sr))
    out = np.zeros((end_n, 2), dtype=np.float64)
    for a, off, g in layers:
        i0 = max(0, int(off * sr))
        n = min(len(a), end_n - i0)
        if n > 0:
            out[i0:i0 + n] += a[:n] * g
    if dur_s is not None and len(out) > int(dur_s * sr):
        out = out[:int(dur_s * sr)]
        fo = min(len(out) // 4, int(sr * 0.04))
        if fo > 1:
            out[-fo:] *= np.linspace(1.0, 0.0, fo)[:, None]
    return out


def punch_master(arr, peak=0.88, target_rms_db=-16.0, max_gain_db=9.0):
    """Gentle studio soft-limiting so punchy shots have real body without digital clipping."""
    if len(arr) == 0:
        return arr
    out = arr.copy()
    # Measure RMS over the active body (first 0.45s or full clip if shorter)
    body = out[:min(len(out), int(OUT_RATE * 0.45))]
    rms = float(np.sqrt(np.mean(body ** 2)))
    if rms > 1e-6:
        want = 10.0 ** (target_rms_db / 20.0)
        gain = min(10.0 ** (max_gain_db / 20.0), want / rms)
        out *= gain
    # Soft-knee limiter above 0.78*peak
    ceil = peak
    knee = ceil * 0.76
    mag = np.abs(out)
    over = mag > knee
    if np.any(over):
        excess = (mag[over] - knee) / max(1e-6, (ceil - knee))
        out[over] = np.sign(out[over]) * (knee + (ceil - knee) * np.tanh(excess))
    pk = float(np.max(np.abs(out)))
    if pk > peak and pk > 1e-6:
        out *= peak / pk
    return out


def normalize(arr, peak=0.88, rms_dbfs=None):
    """Peak-normalize or RMS-match with soft ceiling."""
    if len(arr) == 0:
        return arr
    out = arr.copy()
    if rms_dbfs is not None:
        rms = float(np.sqrt(np.mean(out ** 2)))
        if rms > 1e-6:
            target = 10.0 ** (rms_dbfs / 20.0)
            gain = min(10.0 ** (22.0 / 20.0), target / rms)
            out *= gain
        # Soft-limit brief spikes so RMS target actually sticks instead of collapsing to -30 dB
        knee = peak * 0.78
        mag = np.abs(out)
        over = mag > knee
        if np.any(over):
            excess = (mag[over] - knee) / max(1e-6, (peak - knee))
            out[over] = np.sign(out[over]) * (knee + (peak - knee) * np.tanh(excess))
    pk = float(np.max(np.abs(out)))
    if pk > peak and pk > 1e-6:
        out *= peak / pk
    elif rms_dbfs is None and pk > 1e-6:
        out *= peak / pk
    return out


def _is_single_hit(seg):
    """Score how cleanly ``seg`` reads as ONE crisp transient (lower = cleaner single step)."""
    mono = seg.mean(axis=1)
    sr = OUT_RATE
    hop, win = int(sr * 0.005), int(sr * 0.015)
    n = max(1, (len(mono) - win) // hop)
    env = np.array([math.sqrt(float(np.mean(mono[i * hop:i * hop + win] ** 2))) for i in range(n)])
    mx = float(env.max()) + 1e-12
    en = env / mx
    pk_i = int(np.argmax(en))
    # Penalize secondary peaks separated by >= 50ms after the main hit
    penalty = 0.0
    for i in range(pk_i + 10, len(en) - 1):
        if en[i] > 0.42 and en[i] >= en[i - 1] and en[i] >= en[i + 1]:
            dip = float(en[pk_i:i + 1].min())
            if dip < 0.50 * en[i]:
                penalty += en[i]
    # Also penalize late attack (main peak after 60ms)
    if pk_i > 12:
        penalty += 0.5
    return penalty


def slice_transients(arr, count=3, min_gap_s=0.35, slice_dur_s=0.24, thresh_ratio=0.18, start_s=0.0, prefer_single=True):
    """Extract ``count`` distinct crisp single hits (steps/shots) from a multi-take recording."""
    s0 = int(start_s * OUT_RATE)
    sub = arr[s0:]
    if len(sub) < int(0.1 * OUT_RATE):
        return [trim_silence(arr, max_dur=slice_dur_s)] * count
    win = max(1, int(OUT_RATE * 0.005))
    mono = np.max(np.abs(sub), axis=1)
    n_blk = len(mono) // win
    env = mono[:n_blk * win].reshape(n_blk, win).max(axis=1)
    pk = float(np.max(env)) if len(env) else 0.0
    if pk <= 1e-6:
        return [trim_silence(arr, max_dur=slice_dur_s)] * count
    thr = pk * thresh_ratio
    gap_blk = max(1, int(min_gap_s / 0.005))
    hits = []
    i = 0
    while i < len(env):
        if env[i] >= thr:
            j = i
            while j > 0 and env[j - 1] > pk * 0.06 and (i - j) < 5:
                j -= 1
            sample_i = max(0, j * win - int(OUT_RATE * 0.003))
            hits.append(sample_i)
            i += gap_blk
        else:
            i += 1
    if not hits:
        return [trim_silence(arr, max_dur=slice_dur_s)] * count

    dur_n = int(slice_dur_s * OUT_RATE)
    candidates = []
    for h in hits:
        nxt = next((x for x in hits if x > h + int(0.08 * OUT_RATE)), len(sub))
        end = min(len(sub), h + dur_n, max(h + int(0.09 * OUT_RATE), nxt - int(0.02 * OUT_RATE)))
        if end - h < int(0.07 * OUT_RATE):
            continue
        seg = trim_silence(sub[h:end].copy(), thresh_db=-18.0, pre_ms=3.0, max_dur=slice_dur_s, tail_fade_s=0.04)
        score = _is_single_hit(seg) if prefer_single else 0.0
        candidates.append((score, h, seg))
    if not candidates:
        return [trim_silence(arr, max_dur=slice_dur_s)] * count
    if prefer_single and len(candidates) >= count:
        # Sort by cleanliness first, then spread across the recording
        clean = [c for c in candidates if c[0] < 0.35]
        pool = clean if len(clean) >= count else sorted(candidates, key=lambda x: x[0])[:max(count * 2, count)]
        pool.sort(key=lambda x: x[1])
        picks = [pool[int(k * (len(pool) - 1) / max(1, count - 1))][2] for k in range(count)] if count > 1 else [pool[0][2]]
        return picks
    if len(candidates) >= count:
        return [candidates[int(k * (len(candidates) - 1) / max(1, count - 1))][2] for k in range(count)] if count > 1 else [candidates[0][2]]
    return [candidates[k % len(candidates)][2] for k in range(count)]


def make_seamless_loop(arr, dur_s=6.0, start_s=0.5, xfade_s=0.6):
    """Cut a clean seamless equal-power crossfaded loop."""
    n = int(dur_s * OUT_RATE)
    xf = int(xfade_s * OUT_RATE)
    s0 = int(start_s * OUT_RATE)
    if len(arr) < s0 + n + xf:
        s0 = max(0, (len(arr) - n - xf) // 2)
    if len(arr) < n + xf:
        # Short source: use full length minus xfade
        xf = min(xf, len(arr) // 4)
        n = max(1, len(arr) - xf)
        s0 = 0
    body = arr[s0:s0 + n].copy()
    tail = arr[s0 + n:s0 + n + xf].copy()
    if len(tail) == xf and xf > 1:
        t = np.linspace(0.0, 0.5 * math.pi, xf)[:, None]
        body[:xf] = body[:xf] * np.sin(t) + tail * np.cos(t)
    return body


def speed_shift(arr, factor):
    """Simple pitch/speed shift (factor > 1 = higher/shorter, < 1 = deeper/longer)."""
    n = max(16, int(len(arr) / factor))
    at = np.linspace(0.0, len(arr) - 1.0, n)
    idx = np.arange(len(arr))
    return np.column_stack([np.interp(at, idx, arr[:, c]) for c in range(arr.shape[1])])


def lowpass_stereo(arr, cutoff_hz):
    """Clean FFT lowpass for distant gunshots / muffled variants."""
    n = len(arr)
    freqs = np.fft.rfftfreq(n, 1.0 / OUT_RATE)
    resp = 1.0 / np.sqrt(1.0 + (freqs / max(40.0, cutoff_hz)) ** 4)
    out = np.empty_like(arr)
    for c in range(arr.shape[1]):
        out[:, c] = np.fft.irfft(np.fft.rfft(arr[:, c]) * resp, n)
    return out


def main():
    os.makedirs(CACHE_DIR, exist_ok=True)
    os.makedirs(OUT_DIR, exist_ok=True)

    print(f"Downloading {len(SOURCES)} studio audio sources...")
    cached = {}
    errors = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for key, path, err in ex.map(download_one, SOURCES.keys()):
            if err:
                errors.append((key, err))
                print(f"  FAIL {key}: {err}")
            else:
                cached[key] = path
    print(f"Downloaded/cached {len(cached)}/{len(SOURCES)} sources ({len(errors)} errors).")

    pcm_cache = {}
    def pcm(key):
        if key not in pcm_cache:
            pcm_cache[key] = decode_pcm(cached[key])
        return pcm_cache[key]

    credits = []  # (out_name, src_key)

    def save(out_name, arr, src_key, peak=0.88, rms_dbfs=None, q="5"):
        arr = normalize(arr, peak=peak, rms_dbfs=rms_dbfs)
        encode_ogg(arr, os.path.join(OUT_DIR, f"{out_name}.ogg"), q=q)
        credits.append((out_name, src_key))

    def save_trim(out_name, src_key, max_dur=1.5, peak=0.88, rms_dbfs=None, start_s=0.0, speed=1.0, lp_hz=None):
        if src_key not in cached:
            return
        a = pcm(src_key)
        if start_s > 0.0:
            a = a[int(start_s * OUT_RATE):]
        a = trim_silence(a, max_dur=max_dur)
        if speed != 1.0:
            a = speed_shift(a, speed)
        if lp_hz is not None:
            a = lowpass_stereo(a, lp_hz)
        save(out_name, a, src_key, peak=peak, rms_dbfs=rms_dbfs)

    # =========================================================================
    # 1. MULTI-MATERIAL FOOTSTEPS (3-4 distinct clean single takes per material!)
    # =========================================================================
    FS_PEAK = 0.76
    FS_RMS = -19.5  # consistent perceptual level across all 16 materials

    # Concrete / Asphalt (run & walk & enemy)
    if "fs_asphalt_seq" in cached:
        asph = slice_transients(pcm("fs_asphalt_seq"), count=6, min_gap_s=0.35, slice_dur_s=0.20, thresh_ratio=0.22, start_s=0.1)
        save("footstep", asph[0], "fs_asphalt_seq", peak=FS_PEAK, rms_dbfs=FS_RMS)
        for i in range(3):
            save(f"footstep_{i+1}", asph[i], "fs_asphalt_seq", peak=FS_PEAK, rms_dbfs=FS_RMS)
        for i in range(3):
            save(f"enemy_footstep_{i+1}", speed_shift(asph[i + 3], 0.92), "fs_asphalt_seq", peak=FS_PEAK, rms_dbfs=FS_RMS - 0.5)
    if "fs_conc_1" in cached and "fs_conc_2" in cached:
        c1 = trim_silence(pcm("fs_conc_1"), max_dur=0.21)
        c2 = trim_silence(pcm("fs_conc_2"), max_dur=0.21)
        c3 = trim_silence(pcm("fs_k_conc_1"), max_dur=0.20) if "fs_k_conc_1" in cached else speed_shift(c1, 1.06)
        save("footstep_walk", c1, "fs_conc_1", peak=FS_PEAK * 0.85, rms_dbfs=FS_RMS - 1.5)
        save("footstep_walk_1", c1, "fs_conc_1", peak=FS_PEAK * 0.85, rms_dbfs=FS_RMS - 1.5)
        save("footstep_walk_2", c2, "fs_conc_2", peak=FS_PEAK * 0.85, rms_dbfs=FS_RMS - 1.5)
        save("footstep_walk_3", c3, "fs_k_conc_1", peak=FS_PEAK * 0.85, rms_dbfs=FS_RMS - 1.5)
        save("volkov_step", speed_shift(c2, 0.88), "fs_conc_2", peak=FS_PEAK, rms_dbfs=FS_RMS + 1.0)

    # Metal (solid steel plate — single clean boot hits, no double clangs)
    if "fs_metal_1" in cached and "fs_metal_2" in cached:
        save_trim("footstep_metal_1", "fs_metal_1", max_dur=0.22, peak=FS_PEAK, rms_dbfs=FS_RMS)
        save_trim("footstep_metal_2", "fs_metal_2", max_dur=0.22, peak=FS_PEAK, rms_dbfs=FS_RMS)
        if "fs_metal_seq" in cached:
            ms = slice_transients(pcm("fs_metal_seq"), count=2, min_gap_s=0.50, slice_dur_s=0.22, thresh_ratio=0.24, start_s=0.5)
            save("footstep_metal_3", ms[0], "fs_metal_seq", peak=FS_PEAK, rms_dbfs=FS_RMS)
        else:
            save_trim("footstep_metal_3", "fs_metal_1", max_dur=0.22, peak=FS_PEAK, rms_dbfs=FS_RMS, speed=0.93)

    # Grate (hollow metal catwalk / stairs)
    if "fs_grate_seq" in cached:
        gs = slice_transients(pcm("fs_grate_seq"), count=3, min_gap_s=0.45, slice_dur_s=0.26, thresh_ratio=0.22, start_s=0.05)
        for i, seg in enumerate(gs):
            save(f"footstep_grate_{i+1}", seg, "fs_grate_seq", peak=FS_PEAK, rms_dbfs=FS_RMS)

    # Wood (planks / floorboards / porch / dock / study — single crisp steps, no double knock)
    if "fs_wood_1" in cached and "fs_wood_2" in cached:
        save_trim("footstep_wood_1", "fs_wood_1", max_dur=0.20, peak=FS_PEAK, rms_dbfs=FS_RMS)
        save_trim("footstep_wood_2", "fs_wood_2", max_dur=0.20, peak=FS_PEAK, rms_dbfs=FS_RMS)
        if "fs_k_wood_1" in cached:
            save_trim("footstep_wood_3", "fs_k_wood_1", max_dur=0.20, peak=FS_PEAK, rms_dbfs=FS_RMS)
        else:
            save_trim("footstep_wood_3", "fs_wood_1", max_dur=0.20, peak=FS_PEAK, rms_dbfs=FS_RMS, speed=1.06)

    # Dirt (packed earth / farmyard)
    if "fs_dirt_1" in cached and "fs_dirt_2" in cached:
        d1 = trim_silence(pcm("fs_dirt_1"), max_dur=0.20)
        d2 = trim_silence(pcm("fs_dirt_2"), max_dur=0.20)
        d3 = speed_shift(d1, 0.92)
        for i, (seg, sk) in enumerate([(d1, "fs_dirt_1"), (d2, "fs_dirt_2"), (d3, "fs_dirt_1")]):
            save(f"footstep_dirt_{i+1}", seg, sk, peak=FS_PEAK, rms_dbfs=FS_RMS)
            save(f"m7_dirt_step_{i+1}", seg, sk, peak=FS_PEAK, rms_dbfs=FS_RMS)

    # Grass (pasture / lawn / field)
    if "fs_grass_seq" in cached:
        gr = slice_transients(pcm("fs_grass_seq"), count=3, min_gap_s=0.35, slice_dur_s=0.22, thresh_ratio=0.20, start_s=0.1)
        for i, seg in enumerate(gr):
            save(f"footstep_grass_{i+1}", seg, "fs_grass_seq", peak=FS_PEAK, rms_dbfs=FS_RMS - 0.5)

    # Hay / Leaves (barn straw / brush — single clean straw crunches)
    if "fs_leaves_seq" in cached:
        lv = slice_transients(pcm("fs_leaves_seq"), count=3, min_gap_s=0.40, slice_dur_s=0.21, thresh_ratio=0.22, start_s=1.0)
        for i, seg in enumerate(lv):
            save(f"footstep_hay_{i+1}", seg, "fs_leaves_seq", peak=FS_PEAK, rms_dbfs=FS_RMS - 0.5)

    # Gravel / Debris (ballast / rubble / courtyard gravel — single tight crunch)
    if "fs_gravel_seq" in cached:
        gv = slice_transients(pcm("fs_gravel_seq"), count=3, min_gap_s=0.42, slice_dur_s=0.21, thresh_ratio=0.22, start_s=0.05)
        for i, seg in enumerate(gv):
            save(f"footstep_debris_{i+1}", seg, "fs_gravel_seq", peak=FS_PEAK, rms_dbfs=FS_RMS)
            save(f"footstep_gravel_{i+1}", seg, "fs_gravel_seq", peak=FS_PEAK, rms_dbfs=FS_RMS)

    # Snow (winter customs / rail yard — tight onset, clean single snow crunch)
    for i, sk in enumerate(["fs_snow_1", "fs_snow_2", "fs_snow_3"]):
        if sk in cached:
            seg = trim_silence(pcm(sk), thresh_db=-16.0, pre_ms=3.0, max_dur=0.23, tail_fade_s=0.05)
            save(f"footstep_snow_{i+1}", seg, sk, peak=FS_PEAK, rms_dbfs=FS_RMS)
            if i == 0:
                save("m6_snow_step", seg, sk, peak=FS_PEAK, rms_dbfs=FS_RMS)

    # Wet (rain-slicked asphalt / puddles)
    for i, sk in enumerate(["fs_wet_1", "fs_wet_2", "fs_wet_3"]):
        if sk in cached:
            seg = trim_silence(pcm(sk), thresh_db=-16.0, pre_ms=3.0, max_dur=0.22, tail_fade_s=0.04)
            save(f"footstep_wet_{i+1}", seg, sk, peak=FS_PEAK, rms_dbfs=FS_RMS)

    # Mud (pig pen / wet dirt)
    if "fs_mud_seq" in cached:
        md = slice_transients(pcm("fs_mud_seq"), count=3, min_gap_s=0.45, slice_dur_s=0.24, thresh_ratio=0.20)
        for i, seg in enumerate(md):
            save(f"footstep_mud_{i+1}", seg, "fs_mud_seq", peak=FS_PEAK, rms_dbfs=FS_RMS)

    # Water (flooded ditch / tunnel shallow water — lifted cleanly to match step level)
    if "fs_water_seq" in cached:
        wt = slice_transients(pcm("fs_water_seq"), count=3, min_gap_s=0.50, slice_dur_s=0.30, thresh_ratio=0.22, start_s=0.2)
        for i, seg in enumerate(wt):
            save(f"footstep_water_{i+1}", seg, "fs_water_seq", peak=FS_PEAK, rms_dbfs=FS_RMS)

    # Tile / Marble (mansion grand hall / prison corridor / office)
    for i, sk in enumerate(["fs_rpg_0", "fs_rpg_1", "fs_rpg_2"]):
        if sk in cached:
            save_trim(f"footstep_tile_{i+1}", sk, max_dur=0.20, peak=FS_PEAK, rms_dbfs=FS_RMS)
    if "fs_rpg_5" in cached:
        save_trim("boot_step_tile", "fs_rpg_5", max_dur=0.22, peak=FS_PEAK, rms_dbfs=FS_RMS)

    # Carpet (mansion rug / office / bedroom — intentionally softer)
    for i, sk in enumerate(["fs_k_carp_0", "fs_k_carp_1", "fs_k_carp_2"]):
        if sk in cached:
            save_trim(f"footstep_carpet_{i+1}", sk, max_dur=0.18, peak=FS_PEAK * 0.72, rms_dbfs=FS_RMS - 3.5)

    # =========================================================================
    # 2. WEAPONS, RELOADS, CASINGS & FLYBY (DRY, PUNCHY, ZERO LAG/DOUBLES!)
    # =========================================================================
    # Service Pistol (gunshot): punchy dry Colt M1911 .45 ACP single shot (t=6.88s)
    # layered lightly with tight dry pistol crack so it hits hard outdoors & indoors
    if "gun_m1911_x6" in cached and "gun_pistol" in cached:
        p_body = extract_at(pcm("gun_m1911_x6"), 6.87, 0.48, pre_ms=2.0, fade_out_s=0.16)
        p_snap = trim_silence(pcm("gun_pistol"), thresh_db=-14.0, pre_ms=2.0, max_dur=0.38, tail_fade_s=0.14)
        p_mix = mix_layers([(p_body, 0.0, 0.78), (p_snap, 0.0, 0.55)], dur_s=0.48)
        save("gunshot", punch_master(p_mix, peak=0.90, target_rms_db=-14.5), "gun_m1911_x6", peak=0.90)
        # M8 pistol shot: distinct crisp handgun crack
        p_m8 = extract_at(pcm("gun_m1911_x6"), 15.70, 0.52, pre_ms=2.0, fade_out_s=0.16)
        p_m8_mix = mix_layers([(p_m8, 0.0, 0.65), (p_snap, 0.0, 0.72)], dur_s=0.52)
        save("m8_pistol_shot", punch_master(p_m8_mix, peak=0.90, target_rms_db=-14.5), "gun_pistol", peak=0.90)
    elif "gun_pistol" in cached:
        p_snap = trim_silence(pcm("gun_pistol"), thresh_db=-14.0, pre_ms=2.0, max_dur=0.45, tail_fade_s=0.14)
        save("gunshot", punch_master(p_snap, peak=0.90, target_rms_db=-14.5), "gun_pistol", peak=0.90)
        save("m8_pistol_shot", punch_master(p_snap, peak=0.90, target_rms_db=-14.5), "gun_pistol", peak=0.90)

    # OS-12 Assault Rifle (gunshot_rifle) & M6 Rifle Crack: REAL HK416 shot at t=3.81s!
    if "gun_hk416" in cached:
        hk_shot = extract_at(pcm("gun_hk416"), 3.80, 0.62, pre_ms=2.0, fade_out_s=0.18)
        hk_master = punch_master(hk_shot, peak=0.92, target_rms_db=-13.8)
        save("gunshot_rifle", hk_master, "gun_hk416", peak=0.92)
        save("m6_rifle_crack", hk_master, "gun_hk416", peak=0.92)

    # K-9 Suppressed SMG (gunshot_suppressed) & Trailer Suppressed: real suppressed bolt/gas thump!
    if "gun_silenced" in cached:
        sup = trim_silence(pcm("gun_silenced"), thresh_db=-16.0, pre_ms=2.0, max_dur=0.34, tail_fade_s=0.08)
        sup_m = punch_master(sup, peak=0.86, target_rms_db=-16.5)
        save("gunshot_suppressed", sup_m, "gun_silenced", peak=0.86)
        save("trailer_gun_suppressed", sup_m, "gun_silenced", peak=0.86)

    # Distant Gunshots (gunshot_distant, m6_report_far, m8_rifle_far_1..3):
    # Clean single outdoor shots from AK5 valley recording (t=0.24s, 45.66s, 52.54s, 61.61s)
    # blended lightly with lowpassed HK416 body so distant shots feel full & outdoor-real!
    if "gun_ak5_far" in cached:
        ak5 = pcm("gun_ak5_far")
        # Verified single outdoor shots (61.60s is a full-auto burst — skipped!)
        far_ts = [45.65, 52.53, 0.23, 7.39]
        far_clips = []
        hk_lp = lowpass_stereo(extract_at(pcm("gun_hk416"), 3.80, 0.70, pre_ms=2.0, fade_out_s=0.22), 950.0) if "gun_hk416" in cached else None
        for idx_f, ts in enumerate(far_ts):
            seg = extract_at(ak5, ts, 0.90, pre_ms=3.0, fade_out_s=0.22)
            if hk_lp is not None:
                seg = mix_layers([(normalize(seg, peak=0.80), 0.0, 0.78), (normalize(hk_lp, peak=0.65), 0.0, 0.38)], dur_s=0.90)
            far_clips.append(punch_master(seg, peak=0.82, target_rms_db=-18.5, max_gain_db=14.0))
        save("gunshot_distant", far_clips[0], "gun_ak5_far", peak=0.82)
        save("m6_report_far", far_clips[1], "gun_ak5_far", peak=0.84)
        for i in range(3):
            save(f"m8_rifle_far_{i+1}", far_clips[i], "gun_ak5_far", peak=0.82)

    # M8 Rifle (3 clean single takes — NO doubled shots!) & M8 LMG (4 razor-tight single shots!)
    if "gun_ak4_corridor" in cached:
        ak4 = pcm("gun_ak4_corridor")
        # Verified solo shot timestamps in gun_ak4_corridor.wav (7s+ apart!)
        ak4_ts = [0.44, 7.70, 15.51, 31.44]
        hk_single = extract_at(pcm("gun_hk416"), 3.80, 0.54, pre_ms=2.0, fade_out_s=0.16) if "gun_hk416" in cached else None
        r_takes = []
        for idx_a, ts in enumerate(ak4_ts):
            seg = extract_at(ak4, ts, 0.54, pre_ms=2.0, fade_out_s=0.18)
            r_takes.append(punch_master(seg, peak=0.90, target_rms_db=-14.0))
        # M8 rifle: mix HK416 + 2 distinct AK4 takes so all 3 sound dry, crisp, heavy
        save("m8_rifle_1", punch_master(hk_single, peak=0.90, target_rms_db=-14.0) if hk_single is not None else r_takes[0], "gun_hk416" if hk_single is not None else "gun_ak4_corridor", peak=0.90)
        save("m8_rifle_2", r_takes[0], "gun_ak4_corridor", peak=0.90)
        save("m8_rifle_3", r_takes[1], "gun_ak4_corridor", peak=0.90)
        # M8 LMG: 4 tight 0.34s single-shot heavy 7.62 bursts (no overlap/doubling!)
        for i, ts in enumerate(ak4_ts):
            lmg_s = extract_at(ak4, ts, 0.34, pre_ms=2.0, fade_out_s=0.12)
            save(f"m8_lmg_{i+1}", punch_master(lmg_s, peak=0.90, target_rms_db=-13.8), "gun_ak4_corridor", peak=0.90)

    # Shotguns (user loves shotgun_blast — keep gun_shotgun_slug + gun_rem870_x8, clean peaks!)
    if "gun_rem870_x8" in cached:
        rem = pcm("gun_rem870_x8")
        sh = slice_transients(rem, count=4, min_gap_s=2.0, slice_dur_s=1.05, thresh_ratio=0.35, prefer_single=False)
        for i, seg in enumerate(sh):
            save(f"m8_shot_{i+1}", punch_master(seg, peak=0.90, target_rms_db=-13.5), "gun_rem870_x8", peak=0.90)
        save("m8_shot_slow", punch_master(speed_shift(sh[0], 0.58), peak=0.88, target_rms_db=-14.0), "gun_rem870_x8", peak=0.88)
    if "gun_shotgun_slug" in cached:
        sg = trim_silence(pcm("gun_shotgun_slug"), thresh_db=-16.0, pre_ms=3.0, max_dur=1.25, tail_fade_s=0.14)
        save("shotgun_blast", punch_master(sg, peak=0.91, target_rms_db=-15.5, max_gain_db=4.0), "gun_shotgun_slug", peak=0.91)
    elif "gun_shotgun_wj" in cached:
        save_trim("shotgun_blast", "gun_shotgun_wj", max_dur=1.25, peak=0.91)
    save_trim("shotgun_pump", "gun_shotgun_pump", max_dur=0.60, peak=0.84)
    save_trim("shell_insert", "gun_shell_load", max_dur=0.38, peak=0.80)
    save_trim("m8_safety_click", "gun_safety", max_dur=0.22, peak=0.78)

    # Sniper (sniper_crack, m8_sniper_1, m8_sniper_2 — both massive & authoritative, zero clipping!)
    if "gun_sniper" in cached:
        sn1 = trim_silence(pcm("gun_sniper"), thresh_db=-16.0, pre_ms=2.0, max_dur=1.30, tail_fade_s=0.18)
        sn1_m = punch_master(sn1, peak=0.92, target_rms_db=-13.5, max_gain_db=4.0)
        save("sniper_crack", sn1_m, "gun_sniper", peak=0.92)
        save("m8_sniper_1", sn1_m, "gun_sniper", peak=0.92)
        if "gun_ak4_corridor" in cached:
            # Second sniper take: pitched sniper layered with heavy 7.62 crack (replaces weak clicky M38)
            ak_sn = extract_at(pcm("gun_ak4_corridor"), 31.44, 1.15, pre_ms=2.0, fade_out_s=0.22)
            sn2 = mix_layers([(speed_shift(sn1, 0.94), 0.0, 0.65), (ak_sn, 0.0, 0.65)], dur_s=1.25)
            save("m8_sniper_2", punch_master(sn2, peak=0.92, target_rms_db=-13.5), "gun_sniper", peak=0.92)
    if "gun_mosin_handle" in cached:
        mh = slice_transients(pcm("gun_mosin_handle"), count=2, min_gap_s=0.7, slice_dur_s=0.55, thresh_ratio=0.24, prefer_single=False)
        save("m8_bolt_cycle", normalize(mh[0], peak=0.82, rms_dbfs=-19.0), "gun_mosin_handle", peak=0.82)

    # Reload (WAS 729ms dead air! Now crisp 0.88s mag-out -> mag-in -> bolt-rack right at t=3ms!)
    if "gun_reload_g36" in cached and "gun_cock" in cached:
        g36 = pcm("gun_reload_g36")
        mag_out = extract_at(g36, 4.16, 0.24, pre_ms=3.0, fade_out_s=0.05)
        mag_in = extract_at(g36, 1.55, 0.28, pre_ms=3.0, fade_out_s=0.06)
        bolt = trim_silence(pcm("gun_cock"), thresh_db=-16.0, pre_ms=3.0, max_dur=0.34, tail_fade_s=0.06)
        rel_mix = mix_layers([
            (normalize(mag_out, peak=0.78), 0.00, 0.85),
            (normalize(mag_in, peak=0.86), 0.28, 0.95),
            (normalize(bolt, peak=0.82), 0.56, 0.88),
        ], dur_s=0.90)
        save("reload", normalize(rel_mix, peak=0.84, rms_dbfs=-18.0), "gun_reload_g36", peak=0.84)
    else:
        save_trim("reload", "gun_reload_g36", max_dur=0.95, peak=0.84)

    save_trim("m6_rifle_rack", "gun_cock", max_dur=0.42, peak=0.84)
    save_trim("rifle_handle", "gun_ar15_charge", max_dur=0.32, peak=0.78)
    save_trim("empty_click", "gun_dryfire", max_dur=0.18, peak=0.80)
    save_trim("m6_tink", "gun_casing", max_dur=0.40, peak=0.74)
    save_trim("bullet_snap", "gun_flyby_1", max_dur=0.32, peak=0.86)
    save_trim("m6_whiz", "gun_flyby_2", max_dur=0.32, peak=0.84)
    save_trim("m8_smoke", "gun_smoke_gl", max_dur=0.95, peak=0.84)

    # =========================================================================
    # 3. IMPACTS, GORE, EXPLOSIONS & DESTRUCTION (INSTANT ONSET <= 6ms!)
    # =========================================================================
    save_trim("bullet_impact", "imp_concrete", max_dur=0.35, peak=0.84)
    save_trim("concrete_impact", "imp_concrete", max_dur=0.40, peak=0.86)
    save_trim("m8_dirt_1", "imp_concrete", max_dur=0.35, peak=0.84)
    save_trim("m8_dirt_2", "imp_bullet_og", max_dur=0.35, peak=0.84)
    save_trim("m8_dirt_3", "imp_concrete", max_dur=0.35, peak=0.84, speed=0.92)

    save_trim("bullet_impact_enemy", "imp_body", max_dur=0.32, peak=0.86)
    save_trim("m8_hit_1", "imp_body", max_dur=0.32, peak=0.86)
    save_trim("m8_hit_2", "gore_punch", max_dur=0.32, peak=0.86)
    save_trim("m8_hit_3", "imp_body", max_dur=0.32, peak=0.86, speed=1.07)
    save_trim("m8_hit_far_1", "imp_body", max_dur=0.30, peak=0.76, lp_hz=1400.0)
    save_trim("m8_hit_far_2", "gore_punch", max_dur=0.30, peak=0.76, lp_hz=1400.0)
    save_trim("m8_flesh_1", "gore_punch", max_dur=0.30, peak=0.86)
    save_trim("m8_flesh_2", "imp_body", max_dur=0.30, peak=0.86)
    # Gore crunch/snap: anchor right on the main wet crunch (t=0.48s / 0.55s) so zero pre-click lag!
    if "gore_crunch" in cached:
        gc = extract_at(pcm("gore_crunch"), 0.47, 0.34, pre_ms=3.0, fade_out_s=0.08)
        save("m8_flesh_3", punch_master(gc, peak=0.86, target_rms_db=-16.5), "gore_crunch", peak=0.86)
        save("m8_head_2", punch_master(gc, peak=0.88, target_rms_db=-15.5), "gore_crunch", peak=0.88)
    if "gore_snap" in cached:
        gsn = extract_at(pcm("gore_snap"), 0.54, 0.32, pre_ms=3.0, fade_out_s=0.07)
        save("m6_headshot", punch_master(gsn, peak=0.88, target_rms_db=-15.5), "gore_snap", peak=0.88)
        save("m8_head_1", punch_master(gsn, peak=0.88, target_rms_db=-15.5), "gore_snap", peak=0.88)

    save_trim("m8_hurt_1", "imp_body", max_dur=0.34, peak=0.86, speed=0.88)
    save_trim("m8_hurt_2", "gore_punch", max_dur=0.34, peak=0.86, speed=0.90)
    save_trim("m8_hurt_3", "imp_k_punch", max_dur=0.34, peak=0.86)
    save_trim("melee_hit", "gore_punch", max_dur=0.34, peak=0.88)
    if "rpg_cloth1" in cached:
        sw = lowpass_stereo(speed_shift(trim_silence(pcm("rpg_cloth1"), thresh_db=-18.0, pre_ms=2.0, max_dur=0.26), 1.45), 2400.0)
        save("melee_swing", normalize(sw, peak=0.74, rms_dbfs=-19.0), "rpg_cloth1", peak=0.74)

    save_trim("m8_ric_1", "imp_metal", max_dur=0.48, peak=0.84)
    save_trim("m8_ric_2", "imp_metal", max_dur=0.48, peak=0.84, speed=1.10)
    save_trim("m8_ric_3", "imp_metal", max_dur=0.48, peak=0.84, speed=0.90)
    save_trim("m8_hull_1", "metal_plate", max_dur=0.48, peak=0.84)
    save_trim("m8_hull_2", "metal_barrel", max_dur=0.48, peak=0.84)
    save_trim("m8_hull_3", "imp_metal", max_dur=0.48, peak=0.84)

    # Heavy body fall / landing thuds (pure grounded body thud + cloth, zero rock clatter!)
    if "imp_k_soft" in cached and "imp_k_punch" in cached:
        ks = trim_silence(pcm("imp_k_soft"), thresh_db=-18.0, pre_ms=2.0, max_dur=0.42)
        kp = trim_silence(pcm("imp_k_punch"), thresh_db=-18.0, pre_ms=2.0, max_dur=0.36)
        cl = trim_silence(pcm("rpg_cloth2"), thresh_db=-18.0, pre_ms=2.0, max_dur=0.30) if "rpg_cloth2" in cached else ks
        heavy = mix_layers([
            (normalize(speed_shift(ks, 0.72), peak=0.88), 0.0, 0.80),
            (normalize(speed_shift(kp, 0.78), peak=0.86), 0.0, 0.55),
            (normalize(cl, peak=0.55), 0.02, 0.30),
        ], dur_s=0.48)
        save("m8_fall_heavy", punch_master(heavy, peak=0.88, target_rms_db=-16.5), "imp_k_soft", peak=0.88)
        save("m6_body_thud", punch_master(heavy, peak=0.84, target_rms_db=-17.5), "imp_k_soft", peak=0.84)
        save("m6_land", normalize(speed_shift(ks, 0.88), peak=0.78, rms_dbfs=-19.0), "imp_k_soft", peak=0.78)
    else:
        save_trim("m6_body_thud", "imp_k_soft", max_dur=0.45, peak=0.84)
        save_trim("m8_fall_heavy", "imp_k_soft", max_dur=0.55, peak=0.88, speed=0.78)
    save_trim("m8_fall_light", "imp_k_soft", max_dur=0.38, peak=0.76)

    save_trim("explosion", "explo_urban", max_dur=2.4, peak=0.92)
    save_trim("breach", "explo_mortar", max_dur=1.8, peak=0.90)
    save_trim("m8_barrel_boom", "explo_large", max_dur=2.3, peak=0.92)
    save_trim("m8_subsys_boom", "explo_og", max_dur=2.1, peak=0.92)
    save_trim("m8_flak", "explo_mortar", max_dur=1.15, peak=0.88, speed=1.18)
    save_trim("rig_low_boom", "explo_large", max_dur=2.5, peak=0.92, speed=0.85)
    save_trim("rig_secondary_explosion", "explo_urban", max_dur=2.3, peak=0.92)
    # Molotov explode: authentic beer-bottle shatter RIGHT AT t=0ms + erupting fire roar!
    if "fire_ignite" in cached and "glass_bottle" in cached:
        btl = trim_silence(pcm("glass_bottle"), thresh_db=-16.0, pre_ms=2.0, max_dur=0.55)
        ign = trim_silence(pcm("fire_ignite"), thresh_db=-18.0, pre_ms=3.0, max_dur=1.55)
        mol = mix_layers([(normalize(btl, peak=0.88), 0.0, 0.82), (normalize(ign, peak=0.90), 0.025, 0.90)], dur_s=1.55)
        save("molotov_explode", punch_master(mol, peak=0.90, target_rms_db=-13.5), "fire_ignite", peak=0.90)
    else:
        save_trim("molotov_explode", "fire_ignite", max_dur=1.55, peak=0.90)
    save_trim("molotov_throw", "fire_whoosh", max_dur=0.55, peak=0.76)
    save_trim("rig_fire_burst", "fire_ignite", max_dur=1.45, peak=0.88)
    save_trim("m8_rocket", "fire_whoosh", max_dur=1.35, peak=0.88)
    save_trim("m8_crash", "car_crash", max_dur=1.8, peak=0.90)
    save_trim("rig_metal_collapse", "metal_smash", max_dur=2.0, peak=0.90)
    save_trim("glass_shatter", "glass_pane", max_dur=1.15, peak=0.88)

    # =========================================================================
    # 4. DOORS, RADIO, PHONE, ALARMS, FARM FOLEY, GAP FILLERS & UI
    # =========================================================================
    save_trim("door_open", "door_open", max_dur=0.85, peak=0.80)
    save_trim("door_creak", "door_creak", max_dur=1.05, peak=0.78)
    save_trim("m6_door_creak", "door_creak", max_dur=0.95, peak=0.78)
    save_trim("m7_well_creak", "door_creak", max_dur=0.90, peak=0.74, speed=0.88)
    save_trim("door_rattle", "metal_rattle", max_dur=0.75, peak=0.80)
    save_trim("m6_boxcar_door", "metal_gate", max_dur=1.35, peak=0.84)
    save_trim("m6_doors_close", "metal_factory_door", max_dur=1.15, peak=0.84)
    save_trim("m6_heli_door", "door_close", max_dur=0.80, peak=0.84)
    # Heavy tactical wood door kick / splintering breach (replaces bouncy stick + procedural door_break!)
    if "cc0_wood_break_1" in cached and "cc0_wood_slam_1" in cached:
        wb = trim_silence(pcm("cc0_wood_break_1"), thresh_db=-16.0, pre_ms=2.0, max_dur=0.72)
        ws = trim_silence(pcm("cc0_wood_slam_1"), thresh_db=-16.0, pre_ms=2.0, max_dur=0.55)
        kick = mix_layers([(normalize(ws, peak=0.90), 0.0, 0.85), (normalize(wb, peak=0.88), 0.015, 0.85)], dur_s=0.72)
        kick_m = punch_master(kick, peak=0.90, target_rms_db=-14.5)
        save("m8_door_kick", kick_m, "cc0_wood_break_1", peak=0.90)
        save("door_break", kick_m, "cc0_wood_break_1", peak=0.90)
    else:
        save_trim("m8_door_kick", "wood_crack", max_dur=0.65, peak=0.90, speed=0.78)
        save_trim("door_break", "wood_crack", max_dur=0.65, peak=0.90, speed=0.78)
    if "cc0_metal_slam_1" in cached:
        save_trim("m6_tailgate", "cc0_metal_slam_1", max_dur=0.85, peak=0.86, speed=0.85)
    save_trim("m8_creak", "metal_squeal", max_dur=1.55, peak=0.74)

    save_trim("radio_static", "cb_static_1", max_dur=1.15, peak=0.70)
    save_trim("m6_radio_static", "cb_static_1", max_dur=0.95, peak=0.70)
    save_trim("squelch_head", "cb_start", max_dur=0.32, peak=0.72)
    save_trim("squelch_tail", "cb_start", max_dur=0.28, peak=0.68, speed=1.15)
    save_trim("m8_pa_squelch", "cb_start", max_dur=0.35, peak=0.74)
    save_trim("m8_dead_carrier", "cb_start", max_dur=0.28, peak=0.72)

    save_trim("phone_ring", "phone_ring", max_dur=1.35, peak=0.78)
    save_trim("phone_hangup", "phone_putdown", max_dur=0.48, peak=0.78)
    save_trim("phone_pickup", "phone_putdown", max_dur=0.32, peak=0.72, speed=1.2)
    save_trim("alarm", "alarm_siren", max_dur=2.4, peak=0.72)
    # Deep ominous analog industrial klaxon (lowered + warm-filtered real alarm siren!)
    if "alarm_siren" in cached:
        kl = lowpass_stereo(speed_shift(trim_silence(pcm("alarm_siren"), thresh_db=-20.0, pre_ms=4.0, max_dur=0.45), 0.50), 1700.0)
        save("m8_klaxon", normalize(kl, peak=0.76, rms_dbfs=-16.5), "alarm_siren", peak=0.76)

    # Tactile Cold War mechanical UI click (replaces 10ms hard-cut click!)
    if "cc0_btn_mech" in cached:
        save_trim("menu_click", "cc0_btn_mech", max_dur=0.09, peak=0.68)
    else:
        save_trim("menu_click", "ui_btn_real", max_dur=0.09, peak=0.68)
    save_trim("menu_hover", "ui_hover", max_dur=0.06, peak=0.52)
    save_trim("m6_keyclick", "ui_btn_real", max_dur=0.14, peak=0.70)
    save_trim("m6_switch_click", "ui_wall_sw", max_dur=0.24, peak=0.76)
    save_trim("type_tick", "ui_hover", max_dur=0.05, peak=0.42)
    save_trim("type_tick_1", "ui_hover", max_dur=0.05, peak=0.42)
    save_trim("type_tick_2", "ui_hover", max_dur=0.05, peak=0.42, speed=1.06)
    save_trim("type_tick_3", "ui_hover", max_dur=0.05, peak=0.42, speed=0.94)
    if "cc0_term_beep" in cached:
        save_trim("terminal_beep", "cc0_term_beep", max_dur=0.16, peak=0.65)
        save_trim("m6_terminal_beep", "cc0_term_beep", max_dur=0.16, peak=0.65)
    if "cc0_lock_open" in cached:
        save_trim("m4_cuff_close", "cc0_lock_open", max_dur=0.35, peak=0.78)
    if "cc0_ratchet" in cached:
        save_trim("m7_well_crank", "cc0_ratchet", max_dur=0.55, peak=0.76)
    if "cc0_water_pour" in cached:
        wp = trim_silence(pcm("cc0_water_pour"), thresh_db=-22.0, pre_ms=5.0, max_dur=1.20, tail_fade_s=0.15)
        save("m7_water_pour", normalize(wp, peak=0.72, rms_dbfs=-19.0), "cc0_water_pour", peak=0.72)
    if "cc0_em_monitor" in cached:
        em = make_seamless_loop(pcm("cc0_em_monitor"), dur_s=4.0, start_s=0.4)
        save("crt_whine", em, "cc0_em_monitor", peak=0.45, rms_dbfs=-26.0, q="4")
        save("elec_hum", speed_shift(em, 0.72), "cc0_em_monitor", peak=0.48, rms_dbfs=-25.0, q="4")
    if "cc0_em_room" in cached and "ui_wall_sw" in cached:
        sw = trim_silence(pcm("ui_wall_sw"), thresh_db=-16.0, pre_ms=2.0, max_dur=0.22)
        crk = trim_silence(pcm("wood_crack"), thresh_db=-16.0, pre_ms=2.0, max_dur=0.12) if "wood_crack" in cached else sw
        # Crisp electrical breaker snap (m8_elec_arc / m8_spark_pop keep sharp crackly fallback)
        brk = mix_layers([(normalize(sw, peak=0.86), 0.0, 0.90), (normalize(speed_shift(crk, 1.85), peak=0.65), 0.012, 0.45)], dur_s=0.26)
        save("m8_breaker_pop", normalize(brk, peak=0.86, rms_dbfs=-16.5), "ui_wall_sw", peak=0.86)
    save_trim("pickup", "rpg_gear", max_dur=0.48, peak=0.78)
    save_trim("m8_pickup", "rpg_latch", max_dur=0.35, peak=0.78)
    save_trim("m6_paper", "rpg_book_flip1", max_dur=0.40, peak=0.74)
    save_trim("m6_page_turn", "rpg_book_flip2", max_dur=0.45, peak=0.74)
    save_trim("m6_notebook_close", "rpg_book_close", max_dur=0.35, peak=0.78)
    save_trim("m8_cloth_1", "rpg_cloth1", max_dur=0.32, peak=0.68)
    save_trim("m8_cloth_2", "rpg_cloth2", max_dur=0.32, peak=0.68)
    save_trim("water_drip", "water_drip", max_dur=0.30, peak=0.72)
    save_trim("rig_water_splash", "water_splash", max_dur=1.25, peak=0.86)
    save_trim("m8_bell", "bell_toll", max_dur=3.4, peak=0.80)

    # Farm & metal ladder/rung foley
    save_trim("m7_pig_squeal", "pig_squeal", max_dur=0.95, peak=0.82)
    save_trim("m7_bird", "bird_call", max_dur=1.15, peak=0.72)
    save_trim("m7_well_snap", "wood_crack", max_dur=0.55, peak=0.88)
    save_trim("m7_well_crash", "wood_plank", max_dur=0.95, peak=0.90)
    # Real dry straw/leaves rustle from fs_leaves_seq (replaces wooden clatter!)
    if "fs_leaves_seq" in cached:
        hay = extract_at(pcm("fs_leaves_seq"), 3.58, 0.72, pre_ms=8.0, fade_out_s=0.14)
        save("m7_hay_rustle", normalize(hay, peak=0.72, rms_dbfs=-20.0), "fs_leaves_seq", peak=0.72)
    else:
        save_trim("m7_hay_rustle", "wood_debris", max_dur=0.75, peak=0.72)
    save_trim("m7_crate", "imp_k_wood", max_dur=0.48, peak=0.82)
    save_trim("m7_bucket", "imp_k_metal_2", max_dur=0.42, peak=0.80)
    save_trim("m7_tin_clatter", "metal_plate", max_dur=0.90, peak=0.84)
    save_trim("m7_fence_creak", "door_creak", max_dur=0.90, peak=0.76)
    save_trim("m8_rung_1", "imp_k_metal_1", max_dur=0.30, peak=0.74)
    save_trim("m8_rung_2", "imp_k_metal_2", max_dur=0.30, peak=0.74)
    save_trim("m8_rung_3", "imp_k_metal_1", max_dur=0.30, peak=0.74, speed=0.92)

    # =========================================================================
    # 5. SEAMLESS AMBIENCE & VEHICLE LOOPS (real recordings!)
    # =========================================================================
    if "amb_rain" in cached:
        save("rain", make_seamless_loop(pcm("amb_rain"), dur_s=7.0, start_s=0.5), "amb_rain", peak=0.65, rms_dbfs=-18.5, q="4")
    if "amb_rain_in" in cached:
        save("rain_inside", make_seamless_loop(pcm("amb_rain_in"), dur_s=7.0, start_s=0.5), "amb_rain_in", peak=0.65, rms_dbfs=-19.5, q="4")
    if "amb_wind" in cached:
        wlp = make_seamless_loop(pcm("amb_wind"), dur_s=7.0, start_s=1.0)
        save("wind", wlp, "amb_wind", peak=0.65, rms_dbfs=-19.5, q="4")
        save("m6_wind_bed", wlp, "amb_wind", peak=0.65, rms_dbfs=-19.5, q="4")
        save("m8_road_wind", wlp, "amb_wind", peak=0.65, rms_dbfs=-19.5, q="4")
        save_trim("m6_wind_gust", "amb_wind", max_dur=1.7, peak=0.74)
    if "amb_wind_forest" in cached:
        wf = make_seamless_loop(pcm("amb_wind_forest"), dur_s=7.0, start_s=1.0)
        save("m7_farm_bed", wf, "amb_wind_forest", peak=0.55, rms_dbfs=-22.5, q="4")
    if "veh_heli_onboard" in cached:
        hl = make_seamless_loop(pcm("veh_heli_onboard"), dur_s=4.0, start_s=2.0)
        save("m6_heli_bed", hl, "veh_heli_onboard", peak=0.75, rms_dbfs=-16.5, q="4")
        save("m8_heli", hl, "veh_heli_onboard", peak=0.75, rms_dbfs=-16.5, q="4")
    if "veh_heli_ext" in cached:
        save_trim("m8_rotor_pass", "veh_heli_ext", max_dur=2.4, peak=0.84, start_s=2.0)
        save_trim("m6_heli_away", "veh_heli_ext", max_dur=2.8, peak=0.80, start_s=4.0)
    if "veh_train_freight" in cached:
        tr = make_seamless_loop(pcm("veh_train_freight"), dur_s=5.0, start_s=2.0)
        save("m6_train_idle", tr, "veh_train_freight", peak=0.75, rms_dbfs=-16.5, q="4")
        save("m8_train", tr, "veh_train_freight", peak=0.75, rms_dbfs=-16.5, q="4")
        save_trim("m6_train_depart", "veh_train_freight", max_dur=3.2, peak=0.82, start_s=0.5)
    if "veh_tractor" in cached:
        tc = pcm("veh_tractor")
        ti = make_seamless_loop(tc, dur_s=3.0, start_s=min(4.0, max(0.2, len(tc) / OUT_RATE - 4.0)))
        save("m7_trac_idle", ti, "veh_tractor", peak=0.74, rms_dbfs=-17.5, q="4")
        save("m8_engine", ti, "veh_tractor", peak=0.74, rms_dbfs=-17.0, q="4")
        save("m7_trac_move", speed_shift(ti, 1.18), "veh_tractor", peak=0.76, rms_dbfs=-16.5, q="4")
    if "cc0_gen_loop" in cached:
        gl = make_seamless_loop(pcm("cc0_gen_loop"), dur_s=3.0, start_s=0.2)
        save("m7_gen_idle", gl, "cc0_gen_loop", peak=0.68, rms_dbfs=-19.0, q="4")
    if "cb_static_1" in cached:
        rh = make_seamless_loop(pcm("cb_static_1"), dur_s=4.0, start_s=0.2)
        save("m8_radio_hiss", rh, "cb_static_1", peak=0.55, rms_dbfs=-22.5, q="4")

    # =========================================================================
    # 6. Write CREDITS.md
    # =========================================================================
    lines = [
        "# Real Studio SFX Credits (`assets/sfx/`)\n",
        "\n",
        "All sound files in this directory are genuine studio / field recordings\n",
        "processed via `tools/fetch_real_sfx.py` to 44.1 kHz stereo OGG Vorbis.\n",
        "Sources are royalty-free and commercial-safe (CC0 1.0 Universal or Sonniss GDC Game Audio Bundle License).\n",
        "\n",
        "| Game Sound | Source Pack | License |\n",
        "|---|---|---|\n",
    ]
    for out_name, src_key in sorted(credits):
        _url, lic, pack = SOURCES[src_key]
        lines.append(f"| `{out_name}.ogg` | {pack} | {lic} |\n")
    with open(os.path.join(OUT_DIR, "CREDITS.md"), "w", encoding="utf-8", newline="\n") as f:
        f.writelines(lines)

    total_kb = sum(
        os.path.getsize(os.path.join(OUT_DIR, fn))
        for fn in os.listdir(OUT_DIR) if fn.endswith(".ogg")
    ) / 1024.0
    print(f"DONE: Wrote {len(credits)} real SFX files to {OUT_DIR} ({total_kb/1024.0:.2f} MB total).")


if __name__ == "__main__":
    main()
