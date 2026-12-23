"""Android entry point for Call of Acaristan (python-for-android / Buildozer).

Bootstraps ``src/`` on ``sys.path``, sets ``ACA_PLATFORM=android``, defaults
``ACA_MENU_2D=1`` when ``moderngl`` is absent, and runs the shared ``src/app.py``.
On any fatal exception, writes ``$ANDROID_PRIVATE/crash.txt`` AND renders the
traceback directly on the Android screen so errors are immediately visible.
"""
from __future__ import annotations

import os
import sys
import time
import traceback
from pathlib import Path

os.environ.setdefault("ACA_PLATFORM", "android")
# Single authoritative touch pipeline (TouchOverlay handles FINGER* directly;
# prevents SDL2 from synthesizing duplicate MOUSEBUTTONDOWN/MOTION events).
os.environ.setdefault("SDL_TOUCH_MOUSE_EVENTS", "0")
# Smooth hardware GPU bilinear upscaling when pygame.SCALED stretches to native
# phone resolution (eliminates jagged non-integer nearest-neighbour shimmer).
os.environ.setdefault("SDL_RENDER_SCALE_QUALITY", "1")
# Route Android hardware Back gesture/button to K_AC_BACK instead of killing app.
os.environ.setdefault("SDL_ANDROID_TRAP_BACK_BUTTON", "1")
# Mobile CPU blitter & 3D fast paths (pure env flags read by engine/config
# without creating engine -> mobile imports).
os.environ.setdefault("ACA_FAST_LIGHT", "1")
os.environ.setdefault("ACA_FAST_2D", "1")
os.environ.setdefault("ACA_MOBILE_3D_FAST", "1")
# Keep Main Menu on the instant pre-baked 2D noir backdrop by default on Android
# (avoids full-screen 3D FBO readback stalls on mobile tile GPUs; opt-in 3D via
# ACA_MENU_2D=0).
os.environ.setdefault("ACA_MENU_2D", "1")

ROOT = Path(__file__).resolve().parent
if not (ROOT / "src").is_dir() and (ROOT.parent.parent / "src").is_dir():
    ROOT = ROOT.parent.parent

src_dir = str(ROOT / "src")
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

try:
    os.chdir(ROOT)
except OSError:
    pass


def _write_android_crash(tb_text: str) -> None:
    targets = [Path(os.environ.get("ANDROID_PRIVATE", str(ROOT)))]
    ext_root = os.environ.get("ANDROID_EXTERNAL_STORAGE", "/sdcard")
    if ext_root:
        targets.append(Path(ext_root) / "Android" / "data" / "com.retardovici.acaristan" / "files")
    for base in targets:
        try:
            base.mkdir(parents=True, exist_ok=True)
            with open(base / "crash.txt", "w", encoding="utf-8") as fh:
                fh.write(tb_text)
        except OSError:
            pass


def _show_crash_screen(tb_text: str) -> None:
    """Render a readable fatal traceback on the Android screen until tapped."""
    try:
        try:
            from engine3d import gles as _gles
            _gles.yield_to_display()
        except Exception:
            pass

        import pygame

        if not pygame.get_init():
            pygame.init()
        surf = pygame.display.get_surface()
        if surf is None:
            surf = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        dw, dh = surf.get_size()
        font_h = max(16, min(28, dh // 32))
        font = pygame.font.Font(None, font_h)
        title_font = pygame.font.Font(None, int(font_h * 1.45))

        max_chars = max(36, int((dw - 48) / max(8, font_h * 0.48)))
        lines: list[str] = []
        for raw in tb_text.splitlines():
            if not raw:
                lines.append("")
                continue
            while len(raw) > max_chars:
                lines.append(raw[:max_chars])
                raw = raw[max_chars:]
            lines.append(raw)
        max_lines = max(8, (dh - 110) // (font_h + 3))
        if len(lines) > max_lines:
            lines = ["... (earlier frames omitted) ..."] + lines[-(max_lines - 1):]

        pygame.event.clear()
        clock = pygame.time.Clock()
        shown_at = time.monotonic()
        waiting = True
        while waiting:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    waiting = False
                    break
                if ev.type in (pygame.FINGERDOWN, pygame.MOUSEBUTTONDOWN, pygame.KEYDOWN):
                    if (time.monotonic() - shown_at) >= 1.2:
                        waiting = False
                        break
            surf.fill((18, 10, 12))
            pygame.draw.rect(surf, (190, 50, 50), (12, 12, dw - 24, dh - 24), 3)
            hdr = title_font.render("CALL OF ACARISTAN - ANDROID CRASH (TAP TO EXIT)", True, (255, 110, 95))
            surf.blit(hdr, (24, 24))
            y = 24 + hdr.get_height() + 14
            for ln in lines:
                txt = font.render(ln, True, (238, 232, 224))
                surf.blit(txt, (24, y))
                y += font_h + 3
            pygame.display.flip()
            clock.tick(15)
    except Exception:
        traceback.print_exc(file=sys.stderr)


def main() -> None:
    try:
        import app  # noqa: F401
    except SystemExit as exc:
        if exc.code not in (None, 0):
            tb_text = f"SystemExit({exc.code!r})\n\n" + traceback.format_exc()
            print(tb_text, file=sys.stderr, flush=True)
            _write_android_crash(tb_text)
            _show_crash_screen(tb_text)
        raise
    except BaseException:
        tb_text = traceback.format_exc()
        print(tb_text, file=sys.stderr, flush=True)
        _write_android_crash(tb_text)
        _show_crash_screen(tb_text)
        raise


if __name__ == "__main__":
    main()
