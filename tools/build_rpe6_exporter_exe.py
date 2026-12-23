"""Build the standalone Windows `RPE6 Exporter.exe` with its custom RPE6 icon.

Usage:
    python tools/build_rpe6_exporter_exe.py [--clean] [--icon-only]

Output:
    assets/rpe6_exporter.ico
    apps/RPE6 Exporter.exe    (single portable EXE carrying the full RPE6 payload)
"""
from __future__ import annotations

import argparse
import importlib.util
import io
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
APP_NAME = "RPE6 Exporter"
ICON_PATH = ROOT / "assets" / "rpe6_exporter.ico"
STAGE_DIR = ROOT / "build" / "_rpe6_exporter_payload"

_SKIP_DIRS = frozenset({"__pycache__", ".pytest_cache", ".mypy_cache"})
_SKIP_EXTS = frozenset({".pyc", ".pyo"})


def _draw_rpe6_icon_256():
    """Draw a sharp 256x256 RPE6 Exporter icon (dark terminal frame + 3D engine cube + export chevron)."""
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame

    if not pygame.get_init():
        pygame.init()

    s = pygame.Surface((256, 256), pygame.SRCALPHA)
    s.fill((0, 0, 0, 0))

    # Rounded dark-terminal plate + double bevel border
    outer = pygame.Rect(10, 10, 236, 236)
    inner = pygame.Rect(18, 18, 220, 220)
    pygame.draw.rect(s, (10, 16, 13, 255), outer, border_radius=38)
    pygame.draw.rect(s, (17, 27, 21, 255), inner, border_radius=30)
    pygame.draw.rect(s, (48, 76, 60, 255), outer, width=6, border_radius=38)

    # Subtle terminal grid inside the frame
    grid_col = (24, 38, 30, 255)
    for g in range(44, 220, 28):
        pygame.draw.line(s, grid_col, (26, g), (230, g), 2)
        pygame.draw.line(s, grid_col, (g, 26), (g, 230), 2)

    # Corner L-brackets (signature RPE6 tactical HUD)
    br_col = (68, 255, 154, 255)
    for (x0, y0, dx, dy) in (
        (30, 30, 26, 26),
        (226, 30, -26, 26),
        (30, 226, 26, -26),
        (226, 226, -26, -26),
    ):
        pygame.draw.line(s, br_col, (x0, y0), (x0 + dx, y0), 7)
        pygame.draw.line(s, br_col, (x0, y0), (x0, y0 + dy), 7)

    # Center isometric 3D Engine Cube
    cx, cy = 122, 138
    w, h_top, h_side = 66, 34, 68
    p_top = (cx, cy - h_top * 2)
    p_left = (cx - w, cy - h_top)
    p_right = (cx + w, cy - h_top)
    p_mid = (cx, cy)
    p_bl = (cx - w, cy - h_top + h_side)
    p_br = (cx + w, cy - h_top + h_side)
    p_bot = (cx, cy + h_side)

    # Soft ground shadow under cube
    pygame.draw.ellipse(s, (4, 8, 6, 175), pygame.Rect(cx - 66, cy + h_side - 12, 132, 26))

    # Cube faces
    pygame.draw.polygon(s, (104, 206, 255, 255), [p_top, p_right, p_mid, p_left])   # top (cyan)
    pygame.draw.polygon(s, (26, 74, 52, 255), [p_left, p_mid, p_bot, p_bl])         # left (deep emerald)
    pygame.draw.polygon(s, (56, 218, 134, 255), [p_mid, p_right, p_br, p_bot])      # right (terminal green)

    # Crisp cube seams + bright highlight ridge
    seam = (9, 13, 11, 255)
    pygame.draw.polygon(s, seam, [p_top, p_right, p_br, p_bot, p_bl, p_left], 6)
    pygame.draw.line(s, seam, p_left, p_mid, 6)
    pygame.draw.line(s, seam, p_right, p_mid, 6)
    pygame.draw.line(s, seam, p_mid, p_bot, 6)
    pygame.draw.line(s, (214, 255, 236, 255), p_top, p_right, 4)
    pygame.draw.line(s, (214, 255, 236, 255), p_top, p_left, 4)

    # Amber-gold Export Arrow badge (upper-right)
    badge_c = (192, 66)
    pygame.draw.circle(s, (10, 16, 13, 255), badge_c, 34)
    pygame.draw.circle(s, (255, 196, 92, 255), badge_c, 28)
    pygame.draw.circle(s, (16, 24, 20, 255), badge_c, 22)
    # Up-right export arrow inside badge
    ax, ay = badge_c
    arrow_col = (255, 196, 92, 255)
    pygame.draw.line(s, arrow_col, (ax - 10, ay + 10), (ax + 9, ay - 9), 7)
    pygame.draw.polygon(s, arrow_col, [(ax + 12, ay - 12), (ax - 3, ay - 11), (ax + 11, ay + 3)])

    return s


def build_icon(ico_path: Path = ICON_PATH) -> Path:
    """Write a multi-size Windows .ico (PNG-encoded 16..256 px) using pygame + struct."""
    import pygame

    master = _draw_rpe6_icon_256()
    sizes = (16, 24, 32, 48, 64, 128, 256)
    png_blobs: list[tuple[int, bytes]] = []
    for sz in sizes:
        surf = master if sz == 256 else pygame.transform.smoothscale(master, (sz, sz))
        buf = io.BytesIO()
        pygame.image.save(surf, buf, "PNG")
        png_blobs.append((sz, buf.getvalue()))

    header = struct.pack("<HHH", 0, 1, len(png_blobs))
    offset = 6 + 16 * len(png_blobs)
    entries = []
    for sz, blob in png_blobs:
        dim = 0 if sz >= 256 else sz
        entries.append(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(blob), offset))
        offset += len(blob)

    ico_path.parent.mkdir(parents=True, exist_ok=True)
    ico_path.write_bytes(header + b"".join(entries) + b"".join(b for _, b in png_blobs))
    print(f"Generated icon: {ico_path} ({ico_path.stat().st_size:,} bytes, sizes={sizes})")
    return ico_path


def _copy_tree_clean(src: Path, dst: Path, *, exts: set[str] | None = None) -> int:
    count = 0
    if not src.is_dir():
        return 0
    for item in sorted(src.rglob("*")):
        rel = item.relative_to(src)
        if any(part in _SKIP_DIRS for part in rel.parts):
            continue
        if item.is_dir() or item.suffix.lower() in _SKIP_EXTS:
            continue
        if exts is not None and item.suffix.lower() not in exts:
            continue
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, target)
        count += 1
    return count


def _copy_file_clean(src: Path, dst: Path) -> int:
    if not src.is_file():
        return 0
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return 1


def stage_payload(stage_dir: Path = STAGE_DIR) -> Path:
    """Stage the standalone RPE6 source + texture/font payload for bundling into the EXE."""
    if stage_dir.exists():
        shutil.rmtree(stage_dir)
    stage_dir.mkdir(parents=True, exist_ok=True)

    n = 0
    n += _copy_tree_clean(ROOT / "src" / "engine", stage_dir / "src" / "engine")
    n += _copy_tree_clean(ROOT / "src" / "engine3d", stage_dir / "src" / "engine3d")
    n += _copy_tree_clean(ROOT / "src" / "net", stage_dir / "src" / "net")
    n += _copy_file_clean(ROOT / "src" / "core" / "frame_pacer.py", stage_dir / "src" / "core" / "frame_pacer.py")
    n += _copy_file_clean(ROOT / "src" / "core" / "fixedstep.py", stage_dir / "src" / "core" / "fixedstep.py")
    n += _copy_file_clean(ROOT / "src" / "game" / "perf_governor.py", stage_dir / "src" / "game" / "perf_governor.py")
    n += _copy_file_clean(ROOT / "src" / "cutscenes" / "fire3d.py", stage_dir / "src" / "cutscenes" / "fire3d.py")
    n += _copy_file_clean(ROOT / "src" / "cutscenes" / "death3d.py", stage_dir / "src" / "cutscenes" / "death3d.py")
    n += _copy_tree_clean(ROOT / "assets" / "tex3d", stage_dir / "assets" / "tex3d", exts={".png"})
    n += _copy_tree_clean(ROOT / "assets" / "fonts", stage_dir / "assets" / "fonts", exts={".ttf", ".otf", ".txt"})
    print(f"Staged RPE6 payload: {n} files -> {stage_dir}")
    return stage_dir


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build standalone apps/RPE6 Exporter.exe with custom icon")
    ap.add_argument("--clean", action="store_true", help="Pass --clean to PyInstaller")
    ap.add_argument("--icon-only", action="store_true", help="Only regenerate assets/rpe6_exporter.ico")
    args = ap.parse_args(argv)

    ico = build_icon(ICON_PATH)
    if args.icon_only:
        return 0

    try:
        import tkinter
        import _tkinter
        r_tk = tkinter.Tk()
        r_tk.withdraw()
        r_tk.destroy()
        print(f"Using tkinter from: {tkinter.__file__} ({_tkinter.__file__})")
    except Exception as exc:
        print(f"ERROR: current Python ({sys.executable}) cannot initialize tkinter: {exc}", file=sys.stderr)
        print("Install/use a Python build with Tcl/Tk enabled before building the EXE.", file=sys.stderr)
        return 1

    if importlib.util.find_spec("PyInstaller") is None:
        print("PyInstaller not installed; installing...")
        pip_cmd = [sys.executable, "-m", "pip", "install", "--upgrade", "pyinstaller", "--quiet"]
        if sys.prefix == getattr(sys, "base_prefix", sys.prefix):
            pip_cmd.insert(4, "--user")
        if subprocess.call(pip_cmd, cwd=str(ROOT)) != 0:
            return 1

    from PyInstaller.utils.hooks.tcl_tk import tcltk_info
    if not tcltk_info.available or tcltk_info.tcl_data_missing or tcltk_info.tk_data_missing:
        print(
            f"ERROR: PyInstaller reports Tcl/Tk unavailable for {sys.executable} "
            f"(available={tcltk_info.available}, tcl_missing={tcltk_info.tcl_data_missing}, "
            f"tk_missing={tcltk_info.tk_data_missing}).",
            file=sys.stderr,
        )
        return 1

    payload = stage_payload(STAGE_DIR)
    sep = ";" if os.name == "nt" else ":"
    work_dir = ROOT / "build" / "_rpe6_exporter_work"
    spec_dir = ROOT / "build"
    dist_dir = ROOT / "apps"
    dist_dir.mkdir(parents=True, exist_ok=True)

    # Always wipe stale PyInstaller work/TOC cache so switching Python/venv
    # interpreters cannot leave tkinter marked as MissingModule.
    if work_dir.exists():
        shutil.rmtree(work_dir)
    stale_crash = dist_dir / "crash_rpe6_exporter.txt"
    if stale_crash.exists():
        stale_crash.unlink()

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name", APP_NAME,
        "--icon", str(ico),
        "--distpath", str(dist_dir),
        "--workpath", str(work_dir),
        "--specpath", str(spec_dir),
        "--paths", str(ROOT),
        "--add-data", f"{payload}{sep}rpe6_payload",
        "--add-data", f"{ico}{sep}assets",
        "--hidden-import", "tools.rpe6_export_core",
        "--hidden-import", "tools.rpe6_templates",
        "--hidden-import", "tkinter",
        "--hidden-import", "tkinter.filedialog",
        "--hidden-import", "_tkinter",
        "--collect-submodules", "tkinter",
        "--exclude-module", "pygame",
        "--exclude-module", "numpy",
        "--exclude-module", "moderngl",
        str(ROOT / "rpe6_exporter.py"),
    ]

    print(">", " ".join(cmd))
    rc = subprocess.call(cmd, cwd=str(ROOT))
    if rc != 0:
        return rc

    pyz_toc = work_dir / APP_NAME / "PYZ-00.toc"
    if pyz_toc.is_file() and "'tkinter'" not in pyz_toc.read_text(encoding="utf-8", errors="replace"):
        print("BUILD CHECK FAILED: tkinter was omitted from PYZ-00.toc!", file=sys.stderr)
        return 1

    exe_path = dist_dir / (APP_NAME + (".exe" if os.name == "nt" else ""))
    if not exe_path.is_file():
        print(f"BUILD CHECK FAILED: {exe_path} not found", file=sys.stderr)
        return 1

    chk = subprocess.run([str(exe_path), "--check-gui"], cwd=str(dist_dir), capture_output=True, text=True, timeout=30)
    if chk.returncode != 0 or stale_crash.exists():
        crash_txt = stale_crash.read_text(encoding="utf-8", errors="replace") if stale_crash.exists() else ""
        print(
            f"BUILD CHECK FAILED: EXE could not initialize tkinter GUI (rc={chk.returncode}):\n"
            f"{chk.stdout}{chk.stderr}{crash_txt}",
            file=sys.stderr,
        )
        return 1

    size_mb = exe_path.stat().st_size / (1024 * 1024)
    print(f"BUILD COMPLETE: {exe_path} ({size_mb:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
