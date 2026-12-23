"""Android exporter & readiness checker for Call of Acaristan.

Run from the repo root (or click the target in ``tools/dev_panel.py``):

    python tools/build_mobile.py --check     # verify WSL2 / Buildozer / files
    python tools/build_mobile.py --debug     # build debug APK into dist/mobile/
    python tools/build_mobile.py --release   # build release AAB into dist/mobile/
    python tools/build_mobile.py --clean     # wipe build/android before building

On Windows, Buildozer / python-for-android executes inside WSL2 (Ubuntu) while
keeping all source files and outputs (``dist/mobile/``) in this repo folder.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANDROID_DIR = ROOT / "mobile" / "android"
SPEC_PATH = ANDROID_DIR / "buildozer.spec"
ENTRY_SRC = ANDROID_DIR / "main.py"
RECIPE_PYGAME = ANDROID_DIR / "recipes" / "pygame" / "__init__.py"
RECIPE_GLCONTEXT = ANDROID_DIR / "recipes" / "glcontext" / "__init__.py"
RECIPE_MODERNGL = ANDROID_DIR / "recipes" / "moderngl" / "__init__.py"
ICON_SRC = ROOT / "assets" / "art" / "trailer_icon.png"
ICON_PNG = ANDROID_DIR / "icon.png"
ICON_FG_PNG = ANDROID_DIR / "icon_fg.png"
ICON_BG_PNG = ANDROID_DIR / "icon_bg.png"
PRESPLASH_PNG = ANDROID_DIR / "presplash.png"
VOICE_OGG_CACHE = ROOT / "build" / "android_voice_ogg"
STAGED_MAIN = ROOT / "main.py"
DIST_MOBILE = ROOT / "dist" / "mobile"
BUILD_ANDROID = ROOT / "build" / "android"
_ICON_BG_RGB = (22, 27, 36)  # #161B24 matching trailer_icon slate background

_ANDROID_SYS_LIBS = frozenset({
    "libc.so", "libm.so", "libdl.so", "liblog.so", "libz.so",
    "libandroid.so", "libGLESv1_CM.so", "libGLESv2.so", "libGLESv3.so", "libEGL.so",
    "libOpenSLES.so", "libstdc++.so",
})
_ABI_ELF_MACHINE = {"arm64-v8a": 183, "x86_64": 62}
_CRITICAL_SYM_PREFIXES = (
    "Py", "_Py", "SDL_", "Mix_", "TTF_", "IMG_", "FT_", "png_",
    "pg_", "alphablit", "blit_blend_", "premul_surf_color_by_alpha_",
)


def _parse_elf64_dyn(data: bytes):
    """Parse ELF64 machine, PT_LOAD alignments, dyn exports, global undefs and DT_NEEDED."""
    if len(data) < 64 or data[:4] != b"\x7fELF" or data[4] != 2:
        return None
    mach = struct.unpack_from("<H", data, 18)[0]
    phoff, shoff = struct.unpack_from("<QQ", data, 32)
    phent, phnum, shent, shnum = struct.unpack_from("<HHHH", data, 54)
    aligns = sorted({
        struct.unpack_from("<Q", data, phoff + i * phent + 48)[0]
        for i in range(phnum)
        if struct.unpack_from("<I", data, phoff + i * phent)[0] == 1
    })
    shs = [struct.unpack_from("<IIQQQQIIQQ", data, shoff + i * shent) for i in range(shnum)]
    defs: set[str] = set()
    undefs: set[str] = set()
    needed: list[str] = []
    for sh in shs:
        sh_type, sh_off, sh_size, sh_link, sh_entsize = sh[1], sh[4], sh[5], sh[6], sh[9]
        if sh_type not in (6, 11) or sh_link >= len(shs):
            continue
        str_off = shs[sh_link][4]
        if sh_type == 11:
            step = sh_entsize or 24
            for o in range(sh_off, sh_off + sh_size, step):
                nm, info, _, shndx, _, _ = struct.unpack_from("<IBBHQQ", data, o)
                if not nm:
                    continue
                start = str_off + nm
                end = data.find(0, start)
                if end < 0:
                    continue
                sym = data[start:end].decode("ascii", "replace")
                bind = info >> 4
                if shndx == 0 and bind == 1:
                    undefs.add(sym)
                elif shndx != 0 and bind in (1, 2):
                    defs.add(sym)
        elif sh_type == 6:
            step = sh_entsize or 16
            for o in range(sh_off, sh_off + sh_size, step):
                tag, val = struct.unpack_from("<qQ", data, o)
                if tag == 1:
                    start = str_off + val
                    end = data.find(0, start)
                    if end >= 0:
                        needed.append(data[start:end].decode("ascii", "replace"))
    return (mach, aligns, defs, undefs, needed)


def _verify_apk_native_libs(apk_path: Path) -> tuple[bool, int, list[str]]:
    """Verify every .so inside an APK's libpybundle.so links cleanly against APK/Android libs."""
    issues: list[str] = []
    checked = 0
    with zipfile.ZipFile(apk_path) as zf:
        names = zf.namelist()
        abis = sorted({
            n.split("/")[1]
            for n in names
            if n.startswith("lib/") and n.endswith("/libpybundle.so")
        })
        if not abis:
            return (False, 0, ["APK contains no lib/<abi>/libpybundle.so"])
        for abi in abis:
            expected_mach = _ABI_ELF_MACHINE.get(abi)
            apk_libs: set[str] = set()
            apk_defs: set[str] = set()
            prefix = f"lib/{abi}/"
            for n in names:
                if n.startswith(prefix) and n.endswith(".so") and not n.endswith("/libpybundle.so"):
                    apk_libs.add(n.rsplit("/", 1)[-1])
                    parsed = _parse_elf64_dyn(zf.read(n))
                    if parsed:
                        apk_defs |= parsed[2]
            bundle_bytes = zf.read(f"{prefix}libpybundle.so")
            with tarfile.open(fileobj=io.BytesIO(bundle_bytes), mode="r:*") as tf:
                for member in tf.getmembers():
                    if not member.name.endswith(".so"):
                        continue
                    ef = tf.extractfile(member)
                    if ef is None:
                        continue
                    parsed = _parse_elf64_dyn(ef.read())
                    if parsed is None:
                        continue
                    checked += 1
                    mach, _aligns, _defs, undefs, needed = parsed
                    short = member.name.split("site-packages/")[-1]
                    if expected_mach is not None and mach != expected_mach:
                        issues.append(f"{abi}:{short}: wrong ELF machine {mach} != {expected_mach}")
                    miss_libs = [lib for lib in needed if lib not in apk_libs and lib not in _ANDROID_SYS_LIBS]
                    if miss_libs:
                        issues.append(f"{abi}:{short}: missing DT_NEEDED {miss_libs}")
                    bad_syms = sorted(
                        sym for sym in undefs
                        if sym not in apk_defs and sym.startswith(_CRITICAL_SYM_PREFIXES)
                    )
                    if bad_syms:
                        issues.append(
                            f"{abi}:{short}: {len(bad_syms)} unresolved symbol(s) "
                            f"(e.g. {bad_syms[:6]})"
                        )
    return (not issues, checked, issues)


def _to_wsl_path(path: Path) -> str:
    resolved = path.resolve()
    drive = resolved.drive.rstrip(":").lower()
    rest = resolved.as_posix().split(":", 1)[-1].lstrip("/")
    return f"/mnt/{drive}/{rest}" if drive else resolved.as_posix()


def _decode_wsl_bytes(raw: bytes) -> str:
    if not raw:
        return ""
    if b"\x00" in raw:
        try:
            return raw.decode("utf-16-le", errors="replace").strip()
        except Exception:
            pass
    return raw.decode("utf-8", errors="replace").strip()


def _has_wsl() -> tuple[bool, str]:
    if sys.platform != "win32":
        return (True, "native Linux host")
    wsl = shutil.which("wsl")
    if not wsl:
        return (False, "wsl.exe not found (run `wsl --install` in Admin PowerShell)")
    try:
        res = subprocess.run(
            [wsl, "-e", "uname", "-s"],
            capture_output=True, timeout=10,
        )
        out = _decode_wsl_bytes(res.stdout)
        err = _decode_wsl_bytes(res.stderr)
        combined = f"{out}\n{err}".strip()
        if res.returncode == 0 and "Linux" in out:
            return (True, "WSL2 Linux available")
        if "HCS_E_HYPERV_NOT_INSTALLED" in combined or "virtualization" in combined.lower():
            return (
                False,
                "WSL2 virtualization disabled (enable SVM/VT-x in BIOS + run "
                "`wsl --install --no-distribution` in Admin PowerShell, then reboot)",
            )
        first_line = combined.splitlines()[0] if combined else f"code {res.returncode}"
        return (False, f"WSL unavailable ({first_line})")
    except Exception as exc:
        return (False, f"WSL probe failed: {exc}")


def _has_buildozer() -> tuple[bool, str]:
    if sys.platform != "win32":
        path = shutil.which("buildozer")
        return (bool(path), path or "buildozer not on PATH (`pip install buildozer`)")
    wsl = shutil.which("wsl")
    if not wsl:
        return (False, "requires WSL2")
    try:
        res = subprocess.run(
            [wsl, "-e", "bash", "-lc", "command -v buildozer"],
            capture_output=True, text=True, timeout=8,
        )
        found = res.stdout.strip()
        if res.returncode == 0 and found:
            return (True, f"WSL: {found}")
        return (False, "not installed in WSL (`pip install buildozer cython` inside Ubuntu)")
    except Exception as exc:
        return (False, f"probe failed: {exc}")


def _find_ffmpeg() -> str | None:
    found = shutil.which("ffmpeg")
    if found:
        return found
    for cand in (r"C:\ffmpeg\bin\ffmpeg.exe", "/usr/bin/ffmpeg", "/usr/local/bin/ffmpeg"):
        if os.path.isfile(cand):
            return cand
    return None


def ensure_android_icons(force: bool = False) -> bool:
    """Generate full-bleed Android launcher icon, adaptive layers, and presplash."""
    if not ICON_SRC.is_file():
        return False
    targets = (ICON_PNG, ICON_FG_PNG, ICON_BG_PNG, PRESPLASH_PNG)
    if not force and all(p.is_file() for p in targets):
        src_mt = ICON_SRC.stat().st_mtime
        if all(p.stat().st_mtime >= src_mt for p in targets):
            return True
    from PIL import Image

    raw = Image.open(ICON_SRC).convert("RGBA")
    rw, rh = raw.size
    # trailer_icon.png has black rounded-corner padding outside the dark slate
    # square; replace pure-black corner pixels with the exact slate background
    # so Android circular/squircle/square masks never show dark corner wedges.
    px = raw.load()
    corner_lim = int(min(rw, rh) * 0.22)
    for y in range(rh):
        for x in range(rw):
            in_corner = (x < corner_lim or x >= rw - corner_lim) and (y < corner_lim or y >= rh - corner_lim)
            if in_corner:
                r, g, b, _a = px[x, y]
                if r <= 8 and g <= 8 and b <= 10:
                    px[x, y] = (*_ICON_BG_RGB, 255)

    # 1. Legacy/square launcher icon (512x512 RGB full-bleed).
    icon_sq = Image.new("RGB", (512, 512), _ICON_BG_RGB)
    resized = raw.resize((512, 512), Image.Resampling.LANCZOS)
    icon_sq.paste(resized, (0, 0), resized)
    icon_sq.save(ICON_PNG, format="PNG", optimize=True)

    # 2. Android 8+ adaptive icon background (432x432 solid slate).
    bg = Image.new("RGB", (432, 432), _ICON_BG_RGB)
    bg.save(ICON_BG_PNG, format="PNG", optimize=True)

    # 3. Android 8+ adaptive foreground (432x432 RGBA; emblem scaled to 68%
    #    safe zone with slate backdrop pixels cleanly keyed out via luma/chroma).
    fg = Image.new("RGBA", (432, 432), (0, 0, 0, 0))
    emblem = raw.resize((296, 296), Image.Resampling.LANCZOS)
    epx = emblem.load()
    ew, eh = emblem.size
    for y in range(eh):
        for x in range(ew):
            r, g, b, a = epx[x, y]
            chroma = max(r, g, b) - min(r, g, b)
            luma = 0.299 * r + 0.587 * g + 0.114 * b
            # Keep vivid orange crosshair/yellow dashes (high chroma) and bright
            # off-white cracked "A" (high luma); softly feather border pixels.
            is_vivid = (r - b) > 36 and r > 85
            if is_vivid or luma >= 122:
                continue
            if luma >= 96 and chroma < 24:
                alpha = int(max(0, min(255, (luma - 96) / 26.0 * 255)))
                epx[x, y] = (r, g, b, alpha)
            else:
                epx[x, y] = (r, g, b, 0)
    fg.paste(emblem, ((432 - ew) // 2, (432 - eh) // 2), emblem)
    fg.save(ICON_FG_PNG, format="PNG", optimize=True)

    # 4. Presplash (512x512 centered emblem on matching slate background).
    splash = Image.new("RGB", (512, 512), _ICON_BG_RGB)
    s_emb = raw.resize((320, 320), Image.Resampling.LANCZOS)
    splash.paste(s_emb, ((512 - 320) // 2, (512 - 320) // 2), s_emb)
    splash.save(PRESPLASH_PNG, format="PNG", optimize=True)
    return True


def prepare_mobile_voice_assets() -> tuple[int, int]:
    """Transcode all matched PC voice lines to 44.1 kHz stereo OGG + voice map.

    Restores all 265+ WAV-only lines (Biribel, Bodi, Maru, Alex, Volkov, etc.)
    and eliminates Android SDL2_mixer 24 kHz -> 44.1 kHz resampling distortion.
    Incremental cache lives in ``build/android_voice_ogg/``.
    """
    ffmpeg = _find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError(
            "ffmpeg not found (needed to transcode Android 44.1 kHz OGG voice lines; "
            "install ffmpeg or add C:\\ffmpeg\\bin to PATH)."
        )
    src_str = str(ROOT / "src")
    if src_str not in sys.path:
        sys.path.insert(0, src_str)
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

    from audio import voice as _voice
    _voice._files = None
    _voice._deaths.clear()
    _voice._scan_files()
    matched = dict(_voice._files or {})
    deaths = dict(_voice._deaths or {})
    if not matched:
        raise RuntimeError("audio.voice._scan_files() found 0 voice lines in assets/voice/")

    VOICE_OGG_CACHE.mkdir(parents=True, exist_ok=True)
    manifest_path = VOICE_OGG_CACHE / ".encode_cache.json"
    try:
        cache_meta = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    except Exception:
        cache_meta = {}

    jobs: list[tuple[str, Path, Path, list]] = []
    voice_map_lines: dict[str, str] = {}
    voice_map_deaths: dict[str, str] = {}
    expected_files: set[str] = {"mobile_voice_map.json", ".encode_cache.json"}

    def _queue(key: str, out_name: str, src_path_str: str, target_dict: dict[str, str]) -> None:
        src_p = Path(src_path_str)
        if not src_p.is_file():
            return
        st = src_p.stat()
        sig = [str(src_p.resolve()), int(st.st_size), int(st.st_mtime_ns), "44100_st_q3"]
        out_p = VOICE_OGG_CACHE / out_name
        target_dict[key] = out_name
        expected_files.add(out_name)
        if out_p.is_file() and cache_meta.get(out_name) == sig:
            return
        jobs.append((out_name, src_p, out_p, sig))

    for vo_id, src_p in sorted(matched.items()):
        _queue(vo_id, f"{vo_id}.ogg", src_p, voice_map_lines)
    for who, src_p in sorted(deaths.items()):
        _queue(who, f"death_{who}.ogg", src_p, voice_map_deaths)

    def _encode_one(job):
        out_name, src_p, out_p, sig = job
        tmp_p = out_p.with_suffix(".tmp.ogg")
        cmd = [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(src_p),
            "-vn", "-ar", "44100", "-ac", "2",
            "-c:a", "libvorbis", "-q:a", "3",
            str(tmp_p),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0 or not tmp_p.is_file():
            raise RuntimeError(f"ffmpeg failed on {src_p.name}: {res.stderr.strip()}")
        tmp_p.replace(out_p)
        return (out_name, sig)

    encoded = 0
    if jobs:
        print(f"Transcoding {len(jobs)} mobile voice line(s) to 44.1 kHz OGG Vorbis...")
        workers = min(8, max(2, (os.cpu_count() or 4)))
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
            for out_name, sig in ex.map(_encode_one, jobs):
                cache_meta[out_name] = sig
                encoded += 1

    # Remove stale cached clips no longer in the manifest.
    for existing in list(VOICE_OGG_CACHE.iterdir()):
        if existing.is_file() and existing.name not in expected_files:
            try:
                existing.unlink()
                cache_meta.pop(existing.name, None)
            except OSError:
                pass

    (VOICE_OGG_CACHE / "mobile_voice_map.json").write_text(
        json.dumps({"lines": voice_map_lines, "deaths": voice_map_deaths}, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    manifest_path.write_text(json.dumps(cache_meta, sort_keys=True), encoding="utf-8")
    total_mb = sum(p.stat().st_size for p in VOICE_OGG_CACHE.glob("*.ogg")) / (1024 * 1024)
    print(
        f"Mobile voice bundle ready: {len(voice_map_lines)} lines "
        f"({encoded} newly encoded, {total_mb:.1f} MB total 44.1 kHz OGG)"
    )
    return (len(voice_map_lines), encoded)


def run_check() -> int:
    print("=== Call of Acaristan — Android Export Check ===")
    ensure_android_icons()
    ok = True
    checks = [
        ("mobile/android/buildozer.spec", SPEC_PATH.is_file(), str(SPEC_PATH)),
        ("mobile/android/main.py", ENTRY_SRC.is_file(), str(ENTRY_SRC)),
        ("Android app icon + adaptive", ICON_PNG.is_file() and ICON_FG_PNG.is_file() and ICON_BG_PNG.is_file(), str(ICON_PNG)),
        ("local pygame SIMD recipe", RECIPE_PYGAME.is_file(), str(RECIPE_PYGAME)),
        ("local glcontext GLES3 recipe", RECIPE_GLCONTEXT.is_file(), str(RECIPE_GLCONTEXT)),
        ("local moderngl ARM64 recipe", RECIPE_MODERNGL.is_file(), str(RECIPE_MODERNGL)),
        ("src/mobile/ package", (ROOT / "src" / "mobile" / "platform.py").is_file(), "src/mobile/"),
        ("ffmpeg voice encoder", bool(_find_ffmpeg()), _find_ffmpeg() or "ffmpeg missing"),
    ]
    wsl_ok, wsl_msg = _has_wsl()
    bz_ok, bz_msg = _has_buildozer()
    checks.append(("Linux / WSL2 host", wsl_ok, wsl_msg))
    checks.append(("Buildozer toolchain", bz_ok, bz_msg))

    for label, passed, detail in checks:
        mark = "OK  " if passed else "MISS"
        print(f"  [{mark}] {label:30s} {detail}")
        if not passed:
            ok = False

    print()
    print(f"  Output folder : {DIST_MOBILE}")
    print("  Preview on PC : python acaristan.py --mobile   (or toggle ANDROID PREVIEW in dev_panel.py)")
    if not ok:
        print("\nANDROID CHECK: NOT READY (install missing items above before running --debug/--release)")
        return 1
    print("\nANDROID CHECK: READY")
    return 0


def run_build(mode: str, clean: bool) -> int:
    wsl_ok, wsl_msg = _has_wsl()
    if not wsl_ok:
        print(f"ERROR: {wsl_msg}", file=sys.stderr)
        return 1
    bz_ok, bz_msg = _has_buildozer()
    if not bz_ok:
        print(f"ERROR: Buildozer missing: {bz_msg}", file=sys.stderr)
        return 1

    if clean and BUILD_ANDROID.exists():
        print(f"Cleaning {BUILD_ANDROID} ...")
        shutil.rmtree(BUILD_ANDROID, ignore_errors=True)

    DIST_MOBILE.mkdir(parents=True, exist_ok=True)
    ensure_android_icons()
    prepare_mobile_voice_assets()
    target = "debug" if mode == "debug" else "release"
    wsl_root = _to_wsl_path(ROOT)
    wsl_android = _to_wsl_path(ANDROID_DIR)
    wsl_voice_ogg = _to_wsl_path(VOICE_OGG_CACHE)
    stage_dir = "/root/.buildozer_acaristan/app_src"
    recipes_dir = "/root/.buildozer_acaristan/local_recipes"

    # Sync only lean runtime files into fast native WSL2 ext4 staging so
    # Buildozer never scans Windows NTFS bloat (graphify-out, _radio_cache,
    # raw studio .wavs, shots, .venv, etc.).
    sync_script = (
        "set -e; "
        "if ! command -v rsync >/dev/null 2>&1; then "
        "DEBIAN_FRONTEND=noninteractive apt-get update -qq && apt-get install -y -qq rsync; fi; "
        f"mkdir -p '{stage_dir}/src' '{stage_dir}/assets/voice' '{recipes_dir}'; "
        f"cp -f '{wsl_android}/main.py' '{stage_dir}/main.py'; "
        f"for _img in icon.png icon_fg.png icon_bg.png presplash.png; do "
        f"[ -f '{wsl_android}/'\"$_img\" ] && cp -f '{wsl_android}/'\"$_img\" '{stage_dir}/'\"$_img\"; done; "
        f"rsync -a --delete --exclude='__pycache__/' --exclude='*.pyc' "
        f"'{wsl_android}/recipes/' '{recipes_dir}/'; "
        f"[ -f '{wsl_root}/menu_theme.mp3' ] && cp -u '{wsl_root}/menu_theme.mp3' '{stage_dir}/menu_theme.mp3' || true; "
        f"[ -f '{wsl_root}/version.json' ] && cp -u '{wsl_root}/version.json' '{stage_dir}/version.json' || true; "
        f"rsync -a --delete --exclude='__pycache__/' --exclude='*.pyc' --exclude='graphify-out/' "
        f"'{wsl_root}/src/' '{stage_dir}/src/'; "
        f"rsync -a --delete "
        f"--include='3D/' "
        f"--include='3D/K93D_reticle.png' "
        f"--include='3D/maru_gunship.glb' "
        f"--include='3D/army-helicopter-ipa.glb' "
        f"--include='3D/lowpoly-missile-12s-black.glb' "
        f"--include='3D/scrambler125.glb' "
        f"--exclude='3D/*' --exclude='bin/' --exclude='import/' "
        f"--exclude='music/trailer/' --exclude='music/newtrailer/' "
        f"--exclude='voice/' "
        f"--exclude='*.ico' "
        f"'{wsl_root}/assets/' '{stage_dir}/assets/'; "
        f"mkdir -p '{stage_dir}/assets/voice'; "
        f"rsync -a --delete --exclude='.encode_cache.json' "
        f"'{wsl_voice_ogg}/' '{stage_dir}/assets/voice/'; "
        f"echo \"Staged Android payload: $(du -sh '{stage_dir}' | cut -f1)\"; "
        "for _setup in /root/.buildozer_acaristan/android/platform/build-*/build/other_builds/pygame/*/pygame/Setup; do "
        "_pdir=\"$(dirname \"$_setup\")\"; "
        "if [ -f \"$_setup\" ] && ( ! grep -q 'simd_blitters_sse2.c' \"$_setup\" || [ ! -f \"$_pdir/.acaristan_opt_v2\" ] ); then "
        "echo 'Invalidating stale pygame build (missing SIMD blitters or -O3 ARM64 flags)...'; "
        "rm -rf /root/.buildozer_acaristan/android/platform/build-*/build/other_builds/pygame*; "
        "rm -rf /root/.buildozer_acaristan/android/platform/build-*/build/python-installs/*/*/pygame*; "
        "rm -rf /root/.buildozer_acaristan/android/platform/build-*/dists/*; "
        "break; fi; done; "
        "for _gdir in /root/.buildozer_acaristan/android/platform/build-*/build/other_builds/glcontext/*/glcontext; do "
        "if [ -d \"$_gdir\" ] && [ ! -f \"$_gdir/.acaristan_egl_v2\" ]; then "
        "echo 'Invalidating stale glcontext build (rebuilding egl.cpp PBO + program cache shim)...'; "
        "rm -rf /root/.buildozer_acaristan/android/platform/build-*/build/other_builds/glcontext*; "
        "rm -rf /root/.buildozer_acaristan/android/platform/build-*/build/python-installs/*/*/glcontext*; "
        "rm -rf /root/.buildozer_acaristan/android/platform/build-*/dists/*; "
        "break; fi; done; "
        "if [ -d /opt/buildozer-venv ]; then "
        "export VIRTUAL_ENV=/opt/buildozer-venv; "
        "export PATH=\"/opt/buildozer-venv/bin:$PATH\"; fi; "
        f"cd '{wsl_android}' && buildozer android {target}"
    )

    if sys.platform == "win32":
        cmd = ["wsl", "-e", "bash", "-lc", sync_script]
    else:
        cmd = ["bash", "-lc", sync_script]
    print("Syncing lean Android payload & running Buildozer...")
    res = subprocess.run(cmd, cwd=str(ANDROID_DIR))
    if res.returncode != 0:
        return res.returncode
    if mode == "debug":
        apks = sorted(DIST_MOBILE.glob("*.apk"), key=lambda p: p.stat().st_mtime)
        if apks:
            ok, checked, issues = _verify_apk_native_libs(apks[-1])
            if not ok:
                print(f"APK NATIVE AUDIT FAILED ({apks[-1].name}):", file=sys.stderr)
                for msg in issues:
                    print(f"  - {msg}", file=sys.stderr)
                return 1
            print(f"APK NATIVE AUDIT: OK ({apks[-1].name}, {checked} bundled .so checked, 0 unresolved symbols)")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Export Call of Acaristan for Android")
    ap.add_argument("--check", action="store_true", help="Check Android build readiness only")
    ap.add_argument("--verify-apk", action="store_true", help="Audit the latest built APK in dist/mobile/ for unresolved .so symbols")
    ap.add_argument("--debug", action="store_true", help="Build debug APK into dist/mobile/")
    ap.add_argument("--release", action="store_true", help="Build release AAB into dist/mobile/")
    ap.add_argument("--clean", action="store_true", help="Clean build/android before building")
    args = ap.parse_args(argv)

    if args.verify_apk:
        apks = sorted(DIST_MOBILE.glob("*.apk"), key=lambda p: p.stat().st_mtime)
        if not apks:
            print(f"No APK found in {DIST_MOBILE}", file=sys.stderr)
            return 1
        ok, checked, issues = _verify_apk_native_libs(apks[-1])
        if not ok:
            print(f"APK NATIVE AUDIT FAILED ({apks[-1].name}):", file=sys.stderr)
            for msg in issues:
                print(f"  - {msg}", file=sys.stderr)
            return 1
        print(f"APK NATIVE AUDIT: OK ({apks[-1].name}, {checked} bundled .so checked, 0 unresolved symbols)")
        return 0

    if args.check or (not args.debug and not args.release):
        return run_check()
    mode = "release" if args.release else "debug"
    return run_build(mode, clean=args.clean)


if __name__ == "__main__":
    raise SystemExit(main())
