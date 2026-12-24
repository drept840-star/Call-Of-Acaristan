"""Build the Windows game as a PyInstaller --onedir bundle (no admin needed).

Usage:  python tools/build_windows.py [--clean] [--upgrade-pyinstaller]

Output: dist/Call of Acaristan/
  - Call of Acaristan Launcher.exe  (icon: assets/launcher.ico)
  - Call of Acaristan.exe           (icon: assets/logo.ico)
  - _internal/                      (shared runtime, src data, and assets/)
  - version.json, launcher_config.json (+ optional menu_theme.mp3, README.md)

The folder is self-contained: zip it, or run it from any user-writable path.
bore.exe and playitd.exe (the playit.gg agent) ship once, as part of the assets tree (assets/bin), and are
found at runtime by net.tcp_tunnel.find_bundled() via sys._MEIPASS (which is
<exe dir>/_internal on PyInstaller 6) or the executable's own directory.
Nothing is extracted to a temp dir (onedir) and nothing is installed system-wide.
"""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
NAME = "Call of Acaristan"
LAUNCHER_NAME = "Call of Acaristan Launcher"
SEP = ";" if os.name == "nt" else ":"

_SKIP_DIRS = {"__pycache__", ".git", "graphify-out", "_RETAKES", "TRAILER", "ANNOUNCE_25D", "SHORTS", "DEVLOOGG"}
_SKIP_SUFFIXES = (".pyc", ".pyo", ".pdf", ".blend", ".blend1")
_SKIP_FILES = {"m3cell_balaceanu_patch.py"}


def _is_non_runtime_asset(rel_dir, fname, sibling_names):
    low = fname.lower()
    if low.endswith(_SKIP_SUFFIXES) or low.endswith("_matches.txt") or fname in _SKIP_FILES:
        return True
    norm_dir = rel_dir.replace("\\", "/")
    if norm_dir.startswith("voice") and low.endswith(".wav"):
        ogg_sib = fname[:-4] + ".ogg"
        if any(s.lower() == ogg_sib.lower() for s in sibling_names):
            return True
    return False


def _stage_runtime_assets():
    assets_root = os.path.join(ROOT, "assets")
    stage_root = os.path.join(ROOT, "build", "_assets_stage")
    if os.path.isdir(stage_root):
        shutil.rmtree(stage_root)
    os.makedirs(stage_root, exist_ok=True)
    for d, dirs, files in os.walk(assets_root):
        dirs[:] = sorted(x for x in dirs if x not in _SKIP_DIRS)
        rel = os.path.relpath(d, assets_root)
        dst_dir = stage_root if rel == "." else os.path.join(stage_root, rel)
        os.makedirs(dst_dir, exist_ok=True)
        sibs = set(files)
        for f in sorted(files):
            if _is_non_runtime_asset(rel, f, sibs):
                continue
            src_f = os.path.join(d, f)
            dst_f = os.path.join(dst_dir, f)
            try:
                os.link(src_f, dst_f)
            except OSError:
                shutil.copy2(src_f, dst_f)
    return stage_root


def run(cmd):
    print(">", " ".join(cmd))
    return subprocess.call(cmd, cwd=ROOT)


def _collect_src_bundle():
    # Missions, cutscenes and adapters are imported by name at runtime, and the
    # authored content (meshes, levels, timelines) sits beside the code in src:
    # bundle every package whole plus each non-Python file at its src path.
    src = os.path.join(ROOT, "src")
    game_hidden = []
    launcher_hidden = []
    src_datas = []
    for d, dirs, files in os.walk(src):
        dirs[:] = sorted(x for x in dirs if x not in _SKIP_DIRS)
        rel = os.path.relpath(d, src)
        pkg = "" if rel == "." else rel.replace(os.sep, ".") + "."
        is_pkg = rel == "." or os.path.isfile(os.path.join(d, "__init__.py"))
        for f in sorted(files):
            if f in _SKIP_FILES:
                continue
            if f.endswith(".py"):
                if not is_pkg:
                    continue
                mod = pkg + f[:-3]
                if mod.endswith(".__init__"):
                    mod = mod[:-9]
                if mod not in ("__init__", "app"):
                    if mod == "launcher" or mod.startswith("launcher."):
                        launcher_hidden.append(mod)
                    else:
                        game_hidden.append(mod)
                        if mod.startswith((
                            "engine", "engine.core", "engine.text", "engine.assets",
                        )):
                            launcher_hidden.append(mod)
            elif not f.lower().endswith(_SKIP_SUFFIXES):
                src_datas.append((os.path.join(d, f), rel))
    return game_hidden, launcher_hidden, src_datas


def _write_spec(spec_path, assets_stage, game_icon, launcher_icon,
                game_hidden, launcher_hidden, src_datas):
    src_dir = os.path.join(ROOT, "src")
    # Build from a copy: PyInstaller searches the entry script's folder first, and
    # from the repo root `import launcher` finds launcher.py, not src/launcher.
    game_script = os.path.join(os.path.dirname(spec_path), "_ca_game_entry.py")
    os.makedirs(os.path.dirname(spec_path), exist_ok=True)
    shutil.copyfile(os.path.join(ROOT, "acaristan.py"), game_script)
    # The dev entry point is launcher.py, but a frozen EXE whose entry module is
    # named "launcher" shadows the src/launcher package on import. Use a
    # generated shim with a unique module name so `import launcher` resolves to
    # the real package inside the bundle.
    launcher_script = os.path.join(os.path.dirname(spec_path), "_ca_launcher_entry.py")
    shim = '''"""Generated shim: keep the frozen entry module name distinct from the package."""
import os
import sys
from pathlib import Path

if getattr(sys, "frozen", False):
    ROOT = Path(sys.executable).resolve().parent
else:
    ROOT = Path(__file__).resolve().parent.parent
try:
    os.chdir(ROOT)
except OSError:
    pass

try:
    import importlib.util
    _base = Path(getattr(sys, "_MEIPASS", ROOT / "_internal"))
    _spec = importlib.util.spec_from_file_location("_ca_launcher_cli", str(_base / "launcher.py"))
    _cli = importlib.util.module_from_spec(_spec)
    sys.modules["_ca_launcher_cli"] = _cli
    _spec.loader.exec_module(_cli)
    raise SystemExit(_cli.main())
except SystemExit:
    raise
except BaseException:
    import traceback
    candidates = [Path(sys.executable).resolve().parent / "crash_launcher.txt"]
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates.append(Path(local_app_data) / "CallOfAcaristan" / "crash_launcher.txt")
    for path in candidates:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                traceback.print_exc(file=fh)
            break
        except OSError:
            continue
    raise
'''
    os.makedirs(os.path.dirname(launcher_script), exist_ok=True)
    with open(launcher_script, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(shim)
    game_datas = [(assets_stage, "assets")] + src_datas
    lines = [
        "# -*- mode: python ; coding: utf-8 -*-",
        "# Auto-generated by tools/build_windows.py",
        "from PyInstaller.utils.hooks import collect_all",
        "",
        "_ca_datas, _ca_bins, _ca_hidden = [], [], []",
        "_pg_datas, _pg_bins, _pg_hidden = [], [], []",
        "for _pkg in ('pygame', 'moderngl', 'glcontext'):",
        "    _d, _b, _h = collect_all(_pkg)",
        "    _ca_datas += _d",
        "    _ca_bins += _b",
        "    _ca_hidden += _h",
        "    if _pkg == 'pygame':",
        "        _pg_datas, _pg_bins, _pg_hidden = _d, _b, _h",
        "",
        f"_SRC_DIR = {src_dir!r}",
        f"_GAME_DATAS = {game_datas!r}",
        f"_GAME_HIDDEN = {game_hidden!r}",
        f"_LAUNCHER_HIDDEN = {launcher_hidden!r}",
        "",
        "a_game = Analysis(",
        f"    [{game_script!r}],",
        "    pathex=[_SRC_DIR],",
        "    binaries=_ca_bins,",
        "    datas=_GAME_DATAS + _ca_datas,",
        "    hiddenimports=['pygame', 'pygame._sdl2'] + _GAME_HIDDEN + _ca_hidden,",
        "    hookspath=[],",
        "    hooksconfig={},",
        "    runtime_hooks=[],",
        "    excludes=[],",
        "    noarchive=False,",
        ")",
        "pyz_game = PYZ(a_game.pure)",
        "exe_game = EXE(",
        "    pyz_game,",
        "    a_game.scripts,",
        "    [],",
        "    exclude_binaries=True,",
        f"    name={NAME!r},",
        "    debug=False,",
        "    bootloader_ignore_signals=False,",
        "    strip=False,",
        "    upx=False,",
        "    console=False,",
        "    disable_windowed_traceback=False,",
        f"    icon={game_icon!r},",
        ")",
        "",
        "a_launcher = Analysis(",
        f"    [{launcher_script!r}],",
        "    pathex=[_SRC_DIR],",
        "    binaries=_pg_bins,",
        "    datas=_pg_datas + [(r'''" + os.path.join(ROOT, "launcher.py") + "''', '.')],",
        "    hiddenimports=['pygame', 'pygame._sdl2'] + _LAUNCHER_HIDDEN + _pg_hidden,",
        "    hookspath=[],",
        "    hooksconfig={},",
        "    runtime_hooks=[],",
        "    excludes=[],",
        "    noarchive=False,",
        ")",
        "pyz_launcher = PYZ(a_launcher.pure)",
        "exe_launcher = EXE(",
        "    pyz_launcher,",
        "    a_launcher.scripts,",
        "    [],",
        "    exclude_binaries=True,",
        f"    name={LAUNCHER_NAME!r},",
        "    debug=False,",
        "    bootloader_ignore_signals=False,",
        "    strip=False,",
        "    upx=False,",
        "    console=False,",
        "    disable_windowed_traceback=False,",
        f"    icon={launcher_icon!r},",
        ")",
        "",
        "coll = COLLECT(",
        "    exe_game,",
        "    a_game.binaries,",
        "    a_game.datas,",
        "    exe_launcher,",
        "    a_launcher.binaries,",
        "    a_launcher.datas,",
        "    strip=False,",
        "    upx=False,",
        "    upx_exclude=[],",
        f"    name={NAME!r},",
        ")",
        "",
    ]
    os.makedirs(os.path.dirname(spec_path), exist_ok=True)
    with open(spec_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines))


def _engine_version():
    eng_init = os.path.join(ROOT, "src", "engine", "__init__.py")
    if os.path.isfile(eng_init):
        txt = open(eng_init, encoding="utf-8").read()
        m = re.search(r'__version__\s*=\s*"([^"]+)"', txt)
        if m:
            return m.group(1)
    return "0.1.0"


def _write_root_configs(out_dir):
    ver_src = os.path.join(ROOT, "version.json")
    ver_dst = os.path.join(out_dir, "version.json")
    if os.path.isfile(ver_src):
        shutil.copy2(ver_src, ver_dst)
    else:
        ver = _engine_version()
        with open(ver_dst, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({
                "version": ver,
                "build": "4471",
                "channel": "stable",
                "engine": f"Retardovici Pulse Engine 6 Gold {ver}",
                "headline": "Call of Acaristan",
                "notes": [],
            }, fh, indent=2)
            fh.write("\n")

    cfg_src = os.path.join(ROOT, "launcher_config.json")
    cfg_dst = os.path.join(out_dir, "launcher_config.json")
    if os.path.isfile(cfg_src):
        shutil.copy2(cfg_src, cfg_dst)
    else:
        with open(cfg_dst, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({
                "update_url": "",
                "github_repo": "",
                "check_on_startup": True,
                "gate_play_on_update": True,
                "timeout_seconds": 4.0,
                "allow_downgrade": False,
                "allow_insecure_hosts": [],
                "protect": [],
            }, fh, indent=2)
            fh.write("\n")

    for extra in ("menu_theme.mp3", "README.md"):
        src_extra = os.path.join(ROOT, extra)
        if os.path.isfile(src_extra):
            shutil.copy2(src_extra, os.path.join(out_dir, extra))


def main(argv):
    if run([sys.executable, os.path.join("tools", "download_bore.py")]):
        return 1
    if run([sys.executable, os.path.join("tools", "download_playit.py")]):
        return 1
    if run([sys.executable, os.path.join("tools", "download_fonts.py")]):
        print("WARN: download_fonts.py failed; falling back to existing fonts in assets/fonts/")
    for exe in ("bore.exe", "playitd.exe"):
        if not os.path.isfile(os.path.join(ROOT, "assets", "bin", exe)):
            print("assets/bin/%s missing" % exe)
            return 1
    game_icon = os.path.join(ROOT, "assets", "logo.ico")
    launcher_icon = os.path.join(ROOT, "assets", "launcher.ico")
    for icon_path, label in ((game_icon, "assets/logo.ico"), (launcher_icon, "assets/launcher.ico")):
        if not os.path.isfile(icon_path):
            print("%s missing" % label)
            return 1

    if importlib.util.find_spec("PyInstaller") is None or "--upgrade-pyinstaller" in argv:
        pip_cmd = [sys.executable, "-m", "pip", "install"]
        if sys.prefix == getattr(sys, "base_prefix", sys.prefix):
            pip_cmd.append("--user")
        pip_cmd += ["--upgrade", "pyinstaller", "--quiet"]
        if run(pip_cmd):
            return 1

    assets_stage = _stage_runtime_assets()
    game_hidden, launcher_hidden, src_datas = _collect_src_bundle()
    build_dir = os.path.join(ROOT, "build")
    spec_path = os.path.join(build_dir, NAME + ".spec")
    _write_spec(spec_path, assets_stage, game_icon, launcher_icon,
                game_hidden, launcher_hidden, src_datas)

    cmd = [
        sys.executable, "-m", "PyInstaller", "--noconfirm",
        "--distpath", os.path.join(ROOT, "dist"),
        "--workpath", build_dir,
    ]
    if "--clean" in argv:
        cmd.append("--clean")
    cmd.append(spec_path)
    if run(cmd):
        return 1

    out = os.path.join(ROOT, "dist", NAME)
    stale_bat = os.path.join(out, "Call of Acaristan Launcher.bat")
    if os.path.isfile(stale_bat):
        try:
            os.remove(stale_bat)
        except OSError:
            pass

    game_exe = os.path.join(out, NAME + ".exe")
    launcher_exe = os.path.join(out, LAUNCHER_NAME + ".exe")
    for req_exe in (game_exe, launcher_exe):
        if not os.path.isfile(req_exe):
            print("BUILD CHECK FAILED: %s not built" % req_exe)
            return 1

    from PyInstaller.archive.readers import CArchiveReader
    archive = CArchiveReader(game_exe)
    pyz = next(n for n in archive.toc if n.endswith(".pyz"))
    if "launcher.updater" not in archive.open_embedded_archive(pyz).toc:
        print("BUILD CHECK FAILED: src/launcher missing from the game EXE (menu version, multiplayer version gate)")
        return 1

    found = []
    for exe in ("bore.exe", "playitd.exe"):
        hits = [os.path.join(d, exe) for d, _, f in os.walk(out) if exe in f]
        if not hits:
            print("BUILD CHECK FAILED: %s not bundled" % exe)
            return 1
        found += hits
    for rel_check in ("logo.ico", "launcher.ico", os.path.join("fonts", "Oswald.ttf"), "sfx", "music"):
        hits = [
            os.path.join(out, sub, rel_check)
            for sub in ("assets", os.path.join("_internal", "assets"))
            if os.path.exists(os.path.join(out, sub, rel_check))
        ]
        if not hits:
            print("BUILD CHECK FAILED: assets/%s missing from bundle" % rel_check.replace("\\", "/"))
            return 1

    _write_root_configs(out)
    print("bundled:", *found, sep="\n  ")
    print("Build complete:", out)
    print("Game entry:    ", game_exe)
    print("Launcher entry:", launcher_exe)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
