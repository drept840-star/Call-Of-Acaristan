[app]

# Call of Acaristan — Android Exclusive Build Configuration
# Export via: python tools/build_mobile.py --debug (or from tools/dev_panel.py)
title = Call of Acaristan
package.name = acaristan
package.domain = com.retardovici

# Staged lean runtime tree on fast WSL2 ext4 (synced by tools/build_mobile.py)
source.dir = /root/.buildozer_acaristan/app_src
source.include_exts = py,png,jpg,jpeg,ogg,wav,mp3,ttf,otf,json,gpl,txt,glb
source.exclude_dirs = __pycache__,graphify-out
source.exclude_patterns = *.pyc,*.bak,save_data*.json,settings*.json,profile*.json

version = 0.1.0

# App launcher icon, Android 8+ adaptive icon layers, and launch presplash
icon.filename = %(source.dir)s/icon.png
icon.adaptive_foreground.filename = %(source.dir)s/icon_fg.png
icon.adaptive_background.filename = %(source.dir)s/icon_bg.png
presplash.filename = %(source.dir)s/presplash.png
android.presplash_color = #161B24

# Core Python runtime dependencies (Python 3.11 + pygame 2.6.1 + numpy 2.3.0 + pyjnius)
requirements = python3==3.11.9,hostpython3==3.11.9,pygame==2.6.1,numpy,glcontext,moderngl,pyjnius

orientation = landscape
fullscreen = 1

# Android SDK / NDK targets
android.api = 34
android.minapi = 24
android.archs = arm64-v8a
android.build_tools_version = 34.0.0
android.accept_sdk_license = True
android.allow_backup = True
android.permissions = INTERNET,ACCESS_NETWORK_STATE,CHANGE_WIFI_MULTICAST_STATE,VIBRATE

# SDL2 bootstrap for pygame
p4a.bootstrap = sdl2
p4a.local_recipes = /root/.buildozer_acaristan/local_recipes

[buildozer]
log_level = 2
warn_on_root = 0
build_dir = /root/.buildozer_acaristan
bin_dir = ../../dist/mobile
