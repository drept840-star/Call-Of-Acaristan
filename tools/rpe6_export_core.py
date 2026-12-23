"""rpe6_export_core.py - standalone RPE6 Engine & Starter Project exporter.

Pure Python (no Tkinter, no pygame display required), so it can run from the
GUI app (`rpe6_exporter.py`), CLI (`rpe6_exporter.py --cli`), or automated tests.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent

from tools.rpe6_templates import (  # noqa: E402
    render_agents_md,
    render_engine_map_md,
    render_play_bat,
    render_play_py,
    render_requirements_txt,
    render_starter_game_py,
    render_strings_json,
    render_verify_py,
)

__all__ = [
    "ExportOptions",
    "ExportResult",
    "KITS",
    "TEMPLATES",
    "export_project",
    "find_python_exe",
    "resolve_payload_root",
    "sanitize_folder_name",
    "verify_exported_project",
]

TEMPLATES: list[tuple[str, str, str]] = [
    ("3d_fps", "3D First-Person Room", "Walk around a lit 3D room (WASD + Mouse Look, NPC, shadows, pause menu)"),
    ("3d_tps", "3D Third-Person (OTS)", "Control a blocky character with camera behind them and walk animation"),
    ("2d_topdown", "2D Top-Down Starter", "Clean 2D grid world with smooth wall sliding, camera follow, and pause menu"),
]

KITS: list[tuple[str, str, str, bool]] = [
    ("pacer", "Smooth 60fps Pacer & Auto-Perf", "Smooth frame pacing + automatic GPU quality governor", True),
    ("fire", "3D Fire, Smoke & Embers", "GPU-native procedural flames, smoke plumes, embers & halos (fire3d)", True),
    ("ragdoll", "Ragdoll Deaths", "Hit-context ragdoll physics & weapon drops (death3d)", True),
    ("textures", "Pixel 3D Textures Pack", "33 pixel-art 3D textures + material maps in assets/tex3d/", True),
    ("fonts", "Crisp Pixel Fonts Pack", "Jersey 15, Departure Mono, IBM Plex Mono & Oswald in assets/fonts/", True),
    ("net", "Online / LAN Multiplayer Netcode", "P2P UDP hole-punching, LAN room scanner, room codes & telemetry", False),
]

_SKIP_DIR_NAMES = frozenset({"__pycache__", ".pytest_cache", ".mypy_cache"})
_SKIP_EXTS = frozenset({".pyc", ".pyo"})


@dataclass
class ExportOptions:
    project_name: str = "My RPE6 Game"
    output_dir: Path = field(default_factory=lambda: ROOT.parent / "My_RPE6_Game")
    template: str = "3d_fps"
    include_pacer: bool = True
    include_fire: bool = True
    include_ragdoll: bool = True
    include_textures: bool = True
    include_fonts: bool = True
    include_net: bool = False
    overwrite: bool = False
    run_verify: bool = True

    def selected_kits(self) -> list[str]:
        out = []
        if self.include_pacer:
            out.append("pacer")
        if self.include_fire:
            out.append("fire")
        if self.include_ragdoll:
            out.append("ragdoll")
        if self.include_textures:
            out.append("textures")
        if self.include_fonts:
            out.append("fonts")
        if self.include_net:
            out.append("net")
        return out


@dataclass
class ExportResult:
    ok: bool
    output_dir: Path
    files_written: int
    template: str
    kits: list[str]
    verify_ok: bool | None = None
    verify_output: str = ""
    error: str = ""


def sanitize_folder_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", (name or "").strip()).strip("._-")
    return cleaned or "RPE6_Game"


def resolve_payload_root(repo_root: Path | None = None) -> Path:
    """Return the root containing src/engine + assets for export.

    When running from source, returns the repo root. When running inside a
    frozen PyInstaller EXE, uses a live sibling repo if present, otherwise the
    bundled ``_MEIPASS/rpe6_payload`` directory.
    """
    if repo_root is not None and (Path(repo_root) / "src" / "engine").is_dir():
        return Path(repo_root)
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        if (exe_dir / "src" / "engine").is_dir():
            return exe_dir
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            payload = Path(meipass) / "rpe6_payload"
            if (payload / "src" / "engine").is_dir():
                return payload
    return ROOT


def _is_usable_python(exe: str) -> bool:
    low = exe.lower().replace("/", "\\")
    if "\\windowsapps\\" in low:
        return False
    return Path(exe).is_file()


def find_python_exe(hint_root: Path | None = None) -> list[str] | None:
    """Return an argv prefix to launch a real Python interpreter.

    Inside a frozen EXE, ``sys.executable`` is the EXE itself, so we locate
    a local venv or system Python (``python``, ``python3``, or ``py -3``),
    skipping Microsoft Store ``WindowsApps`` stubs.
    """
    if not getattr(sys, "frozen", False):
        return [sys.executable]
    if hint_root is not None:
        for rel in (".venv/Scripts/python.exe", "venv/Scripts/python.exe", ".venv/bin/python"):
            cand = Path(hint_root) / rel
            if cand.is_file():
                return [str(cand)]
    for name in ("python", "python3"):
        found = shutil.which(name)
        if found and _is_usable_python(found):
            return [found]
    py_launcher = shutil.which("py")
    if py_launcher and _is_usable_python(py_launcher):
        return [py_launcher, "-3"]
    return None


def _copy_tree(src: Path, dst: Path, *, exts: set[str] | None = None) -> int:
    count = 0
    for item in sorted(src.rglob("*")):
        rel = item.relative_to(src)
        if any(part in _SKIP_DIR_NAMES for part in rel.parts):
            continue
        if item.is_dir():
            continue
        if item.suffix.lower() in _SKIP_EXTS:
            continue
        if exts is not None and item.suffix.lower() not in exts:
            continue
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, target)
        count += 1
    return count


def _copy_file(src: Path, dst: Path) -> int:
    if not src.exists():
        return 0
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return 1


def _write_text(dst: Path, content: str) -> int:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with open(dst, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
    return 1


def _validate_target(out_dir: Path, repo_root: Path, overwrite: bool) -> str | None:
    resolved_out = out_dir.resolve()
    resolved_repo = repo_root.resolve()
    if resolved_out == resolved_repo:
        return "Output folder cannot be the Call of Acaristan project root itself."
    for protected in (resolved_repo / "src", resolved_repo / "tools", resolved_repo / "assets"):
        if resolved_out == protected or protected in resolved_out.parents:
            return f"Output folder cannot be inside {protected}."
    if resolved_out.exists() and any(resolved_out.iterdir()) and not overwrite:
        return (
            f"Folder already exists and is not empty: {resolved_out}\n"
            "Pick a fresh folder name or tick 'Overwrite existing folder'."
        )
    return None


def verify_exported_project(project_dir: Path) -> tuple[bool, str]:
    project_dir = Path(project_dir).resolve()
    py_cmd = find_python_exe(project_dir)
    if not py_cmd:
        return False, "Python interpreter not found on PATH to run verify.py."
    env = dict(os.environ)
    env["SDL_VIDEODRIVER"] = "dummy"
    env["SDL_AUDIODRIVER"] = "dummy"
    try:
        res = subprocess.run(
            [*py_cmd, str(project_dir / "verify.py")],
            cwd=str(project_dir),
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        out = (res.stdout + res.stderr).strip()
        return res.returncode == 0, out
    except Exception as exc:
        return False, f"Verification failed to launch: {exc}"


def export_project(
    opts: ExportOptions,
    repo_root: Path | None = None,
    progress_cb: Callable[[str], None] | None = None,
) -> ExportResult:
    def log(msg: str) -> None:
        if progress_cb is not None:
            progress_cb(msg)

    valid_templates = {t[0] for t in TEMPLATES}
    if opts.template not in valid_templates:
        return ExportResult(False, Path(opts.output_dir), 0, opts.template, [], error=f"Unknown template: {opts.template}")

    source_root = resolve_payload_root(repo_root)
    if not (source_root / "src" / "engine").is_dir():
        return ExportResult(False, Path(opts.output_dir), 0, opts.template, [], error=f"RPE6 engine payload not found under {source_root}")

    out_dir = Path(opts.output_dir)
    err = _validate_target(out_dir, source_root, opts.overwrite)
    if err:
        return ExportResult(False, out_dir, 0, opts.template, opts.selected_kits(), error=err)

    if out_dir.exists() and opts.overwrite:
        log(f"Cleaning existing folder: {out_dir}")
        for child in list(out_dir.iterdir()):
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()
    out_dir.mkdir(parents=True, exist_ok=True)

    written = 0
    kits = opts.selected_kits()

    log("Copying core RPE6 Engine (src/engine/)...")
    written += _copy_tree(source_root / "src" / "engine", out_dir / "src" / "engine")

    log("Copying RPE6 3D Renderer (src/engine3d/)...")
    written += _copy_tree(source_root / "src" / "engine3d", out_dir / "src" / "engine3d")

    kits_dst = out_dir / "src" / "rpe6_kits"
    kit_exports: list[str] = []
    if opts.include_pacer:
        log("Adding kit: Smooth 60fps Frame Pacer & Perf Governor...")
        written += _copy_file(source_root / "src" / "core" / "frame_pacer.py", kits_dst / "frame_pacer.py")
        written += _copy_file(source_root / "src" / "game" / "perf_governor.py", kits_dst / "perf_governor.py")
        kit_exports.extend(["frame_pacer", "perf_governor"])
    if opts.include_fire:
        log("Adding kit: 3D Fire, Smoke & Embers (fire3d)...")
        written += _copy_file(source_root / "src" / "cutscenes" / "fire3d.py", kits_dst / "fire3d.py")
        kit_exports.append("fire3d")
    if opts.include_ragdoll:
        log("Adding kit: Ragdoll Deaths (death3d)...")
        written += _copy_file(source_root / "src" / "cutscenes" / "death3d.py", kits_dst / "death3d.py")
        kit_exports.append("death3d")
    if kit_exports:
        written += _write_text(
            kits_dst / "__init__.py",
            '"""Optional standalone RPE6 engine kits exported with this project."""\n'
            f"__all__ = {kit_exports!r}\n",
        )

    if opts.include_net:
        log("Adding kit: Online / LAN Multiplayer Netcode (src/net/ + fixedstep)...")
        written += _copy_tree(source_root / "src" / "net", out_dir / "src" / "net")
        written += _write_text(out_dir / "src" / "core" / "__init__.py", '"""Minimal core helpers for netcode."""\n')
        written += _copy_file(source_root / "src" / "core" / "fixedstep.py", out_dir / "src" / "core" / "fixedstep.py")

    if opts.include_textures and (source_root / "assets" / "tex3d").is_dir():
        log("Copying Pixel 3D Textures (assets/tex3d/)...")
        written += _copy_tree(source_root / "assets" / "tex3d", out_dir / "assets" / "tex3d", exts={".png"})

    if opts.include_fonts and (source_root / "assets" / "fonts").is_dir():
        log("Copying Pixel Fonts (assets/fonts/)...")
        written += _copy_tree(
            source_root / "assets" / "fonts",
            out_dir / "assets" / "fonts",
            exts={".ttf", ".otf", ".txt"},
        )

    log(f"Generating starter game ({opts.template})...")
    written += _write_text(out_dir / "play.py", render_play_py(opts.project_name))
    written += _write_text(out_dir / "Play Game.bat", render_play_bat(opts.project_name))
    written += _write_text(out_dir / "requirements.txt", render_requirements_txt())
    written += _write_text(out_dir / "src" / "game" / "__init__.py", f'"""{opts.project_name} game package."""\n')
    written += _write_text(
        out_dir / "src" / "game" / "main.py",
        render_starter_game_py(opts.project_name, opts.template),
    )
    written += _write_text(
        out_dir / "src" / "game" / "content" / "strings" / "en.json",
        render_strings_json(opts.project_name),
    )

    log("Generating AI Agent Manual (AGENTS.md + ENGINE_MAP.md) & verify.py...")
    written += _write_text(
        out_dir / "AGENTS.md",
        render_agents_md(opts.project_name, opts.template, kits, opts.include_net),
    )
    written += _write_text(
        out_dir / "ENGINE_MAP.md",
        render_engine_map_md(out_dir, opts.project_name, kits, opts.include_net),
    )
    written += _write_text(
        out_dir / "verify.py",
        render_verify_py(opts.template, kits, opts.include_net),
    )

    log(f"Exported {written} files into {out_dir}")

    verify_ok = None
    verify_out = ""
    if opts.run_verify:
        log("Running self-test (python verify.py)...")
        verify_ok, verify_out = verify_exported_project(out_dir)
        for line in verify_out.splitlines():
            log("  " + line)
        if not verify_ok:
            return ExportResult(
                ok=False,
                output_dir=out_dir,
                files_written=written,
                template=opts.template,
                kits=kits,
                verify_ok=False,
                verify_output=verify_out,
                error="Export finished, but verify.py reported an issue (see log).",
            )

    log("READY! Paste this folder to any AI Agent to build your new game.")
    return ExportResult(
        ok=True,
        output_dir=out_dir,
        files_written=written,
        template=opts.template,
        kits=kits,
        verify_ok=verify_ok,
        verify_output=verify_out,
    )
