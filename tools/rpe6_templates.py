"""rpe6_templates.py - starter game, verify script, and AI manual templates for exported RPE6 projects.

Pure string/AST generators with zero runtime side effects. Every generated
template uses only verified RPE6 public APIs (`engine.core`, `engine.scene`,
`engine.text`, `engine.ui`, `engine3d`, and optional `rpe6_kits`).
"""
from __future__ import annotations

import ast
import json
from datetime import datetime
from pathlib import Path

__all__ = [
    "render_agents_md",
    "render_ai_prompt",
    "render_engine_map_md",
    "render_play_bat",
    "render_play_py",
    "render_requirements_txt",
    "render_starter_game_py",
    "render_strings_json",
    "render_verify_py",
]


def render_play_py(project_name: str) -> str:
    return (
        '"""' + project_name + ' - standalone RPE6 game entry point.\n'
        '\n'
        'Run:\n'
        '    python play.py                   # launch the game\n'
        '    python play.py --headless-check  # render 3 headless frames and exit\n'
        '"""\n'
        'from __future__ import annotations\n'
        '\n'
        'import argparse\n'
        'import os\n'
        'import sys\n'
        'from pathlib import Path\n'
        '\n'
        'ROOT = Path(__file__).resolve().parent\n'
        '_SRC = str(ROOT / "src")\n'
        'if _SRC not in sys.path:\n'
        '    sys.path.insert(0, _SRC)\n'
        '\n'
        'try:\n'
        '    os.chdir(ROOT)\n'
        'except OSError:\n'
        '    pass\n'
        '\n'
        '\n'
        'def main(argv: list[str] | None = None) -> int:\n'
        '    ap = argparse.ArgumentParser(description=' + repr(project_name) + ')\n'
        '    ap.add_argument("--headless-check", action="store_true",\n'
        '                    help="Boot headless, simulate 3 frames, verify renderer, and exit.")\n'
        '    ap.add_argument("--software", action="store_true",\n'
        '                    help="Force the software 3D renderer instead of OpenGL.")\n'
        '    args = ap.parse_args(argv)\n'
        '    if args.software:\n'
        '        os.environ["ACARISTAN_RENDERER"] = "software"\n'
        '    if args.headless_check:\n'
        '        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")\n'
        '        os.environ.setdefault("SDL_AUDIODRIVER", "dummy")\n'
        '    from game.main import run\n'
        '    return run(headless_check=args.headless_check)\n'
        '\n'
        '\n'
        'if __name__ == "__main__":\n'
        '    raise SystemExit(main())\n'
    )


def render_play_bat(project_name: str) -> str:
    return (
        "@echo off\n"
        "setlocal\n"
        "cd /d \"%~dp0\"\n"
        f"title {project_name}\n"
        "where python >nul 2>nul\n"
        "if %errorlevel%==0 (\n"
        "    python play.py %*\n"
        ") else (\n"
        "    py -3 play.py %*\n"
        ")\n"
        "if errorlevel 1 pause\n"
    )


def render_requirements_txt() -> str:
    return (
        "pygame-ce>=2.5.0\n"
        "numpy>=1.26.0\n"
        "moderngl>=5.10.0\n"
    )


def render_strings_json(project_name: str) -> str:
    data = {
        "game.title": project_name,
        "game.subtitle": "Powered by RPE6 Engine",
        "hud.pause": "PAUSED",
        "hud.resume_hint": "ESC Resume  |  Q Quit",
        "hud.fps_hint": "WASD Move  |  Click Mouse Look  |  ESC Pause",
        "hud.tps_hint": "WASD Move  |  Mouse Orbit  |  ESC Pause",
        "hud.2d_hint": "WASD Move  |  Shift Sprint  |  ESC Pause",
    }
    return json.dumps(data, indent=2) + "\n"


_STARTER_COMMON = '''"""Starter game powered by RPE6."""
from __future__ import annotations

import math
from pathlib import Path
import pygame

from engine.core import App, Settings, now_s
from engine.scene import Scene, SceneStack
from engine.text import T, load_strings
from engine.ui import Theme

ROOT = Path(__file__).resolve().parents[2]
PROJECT_TITLE = "__PROJECT_NAME__"
WIDTH, HEIGHT = 1000, 700


def _load_font(size: int, display: bool = False) -> pygame.font.Font:
    candidates = (
        ("Jersey15-Regular.ttf", "Oswald.ttf")
        if display
        else ("DepartureMono-Regular.otf", "IBMPlexMono-Regular.ttf")
    )
    for name in candidates:
        p = ROOT / "assets" / "fonts" / name
        if p.exists():
            try:
                return pygame.font.Font(str(p), size)
            except Exception:
                pass
    return pygame.font.SysFont("Consolas", size)


def _make_theme() -> Theme:
    th = Theme(
        size=(WIDTH, HEIGHT),
        font_title=_load_font(42, display=True),
        font_terminal=_load_font(16, display=False),
        font_terminal_small=_load_font(13, display=False),
        font_prompt=_load_font(15, display=False),
    )
    th.extra["tactical_hud"] = True
    return th


def _make_pacer():
    try:
        from rpe6_kits.frame_pacer import Pacer
        return Pacer()
    except ImportError:
        return None


class PauseOverlay(Scene):
    overlay = True
    passthrough_update = False

    def __init__(self, theme: Theme) -> None:
        super().__init__("PAUSE")
        self.theme = theme

    def handle(self, ctx: App, events) -> bool:
        for ev in events:
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    self.stack.pop()
                    return True
                if ev.key == pygame.K_q:
                    ctx.quit(0)
                    return True
        return True

    def draw(self, ctx: App, alpha: float) -> None:
        surf = ctx.screen
        dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        dim.fill((6, 10, 12, 165))
        surf.blit(dim, (0, 0))
        panel = self.theme.panel(360, 140, stripe=self.theme.c_terminal)
        px = (WIDTH - 360) // 2
        py = (HEIGHT - 140) // 2
        surf.blit(panel, (px, py))
        title = self.theme.font_title.render(T("hud.pause"), False, self.theme.c_white)
        hint = self.theme.font_terminal.render(T("hud.resume_hint"), False, self.theme.c_terminal)
        surf.blit(title, (px + (360 - title.get_width()) // 2, py + 24))
        surf.blit(hint, (px + (360 - hint.get_width()) // 2, py + 90))
'''


_STARTER_3D_SHARED = '''
from engine3d import Renderer
from engine3d.core import Light, Mesh, box, disc_xz, m_apply, m_mul, quad_xz, rot_x, rot_y
from engine3d.textures import tex


def _faces_dyn(mesh: Mesh) -> list:
    return [(f[0], f[1], f[2], f[3], None, f[4]) for f in mesh.faces]


def _xform_verts(mesh: Mesh, mat, pos: tuple[float, float, float]) -> list:
    px, py, pz = pos
    out = []
    for v in mesh.verts:
        rx, ry, rz = m_apply(mat, v)
        out.append((rx + px, ry + py, rz + pz))
    return out


def _build_courtyard() -> Mesh:
    m = Mesh()
    floor_col = tex("concrete", like=(72, 78, 84), tint=True)
    wall_col = tex("brick", like=(112, 92, 82), tint=True)
    pillar_col = tex("ashlar", like=(126, 130, 136), tint=True)
    crate_col = tex("crate", like=(128, 96, 62), tint=True)

    m.add(quad_xz(-14.0, -14.0, 14.0, 14.0, 0.0, floor_col, layer=0))
    m.add(disc_xz(0.0, 4.0, 2.2, 0.01, (56, 62, 68), n=12, layer=1))

    # Perimeter walls
    m.add(box(28.0, 4.4, 0.8, wall_col, center=(0.0, 2.2, 14.0)))
    m.add(box(28.0, 4.4, 0.8, wall_col, center=(0.0, 2.2, -14.0)))
    m.add(box(0.8, 4.4, 28.0, wall_col, center=(14.0, 2.2, 0.0)))
    m.add(box(0.8, 4.4, 28.0, wall_col, center=(-14.0, 2.2, 0.0)))

    # Corner pillars & cover crates
    for sx in (-6.5, 6.5):
        for sz in (-6.5, 6.5):
            m.add(box(1.1, 4.0, 1.1, pillar_col, center=(sx, 2.0, sz)))
    m.add(box(1.4, 1.1, 1.4, crate_col, center=(-3.2, 0.55, 5.4)))
    m.add(box(1.1, 0.9, 1.1, crate_col, center=(-2.1, 0.45, 6.2)))
    m.add(box(1.6, 1.2, 1.2, crate_col, center=(4.0, 0.60, 2.6)))

    # Glowing beacon lamp post
    m.add(box(0.18, 3.6, 0.18, (46, 52, 58), center=(0.0, 1.8, 8.8)))
    m.add(box(0.42, 0.28, 0.42, (255, 224, 152), center=(0.0, 3.74, 8.8), emissive=True))
    return m


def _build_blocky_actor(phase: float, moving: float, coat=(48, 72, 92)) -> Mesh:
    """Compact articulated blocky character built with engine3d.core primitives."""
    m = Mesh()
    sw = math.sin(phase) * 28.0 * moving
    skin = (202, 166, 134)
    pants = (34, 40, 48)
    boots = (18, 20, 24)
    hair = (36, 30, 28)

    # Legs (hip pivot at y=0.84)
    for side, ang in ((-1, sw), (1, -sw)):
        leg = Mesh()
        leg.add(box(0.18, 0.72, 0.20, pants, center=(0.0, -0.36, 0.0)))
        leg.add(box(0.19, 0.14, 0.26, boots, center=(0.0, -0.77, 0.03)))
        m.add(leg, rot_x(ang), (side * 0.13, 0.84, 0.0))

    # Torso & head
    m.add(box(0.48, 0.58, 0.26, coat, center=(0.0, 1.14, 0.0)))
    m.add(box(0.30, 0.30, 0.28, skin, center=(0.0, 1.62, 0.0)))
    m.add(box(0.32, 0.10, 0.30, hair, center=(0.0, 1.76, -0.01)))

    # Arms (shoulder pivot at y=1.36)
    for side, ang in ((-1, -sw * 0.75), (1, sw * 0.75)):
        arm = Mesh()
        arm.add(box(0.14, 0.52, 0.15, coat, center=(0.0, -0.26, 0.0)))
        arm.add(box(0.12, 0.12, 0.12, skin, center=(0.0, -0.56, 0.0)))
        m.add(arm, rot_x(ang), (side * 0.33, 1.36, 0.0))
    return m
'''


_STARTER_3D_FPS = '''
class PlayScene(Scene):
    def __init__(self, theme: Theme, headless_check: bool = False) -> None:
        super().__init__("PLAY_3D_FPS")
        self.theme = theme
        self.headless_check = headless_check
        self.renderer = None
        self.buf = None
        self.pos = [0.0, 1.68, -6.0]
        self.yaw = 0.0
        self.pitch = -3.0
        self.captured = False
        self.time_s = 0.0
        self._npc_mesh = _build_blocky_actor(0.0, 0.0, coat=(118, 62, 52))
        self._npc_faces = _faces_dyn(self._npc_mesh)

    def on_enter(self, ctx: App) -> None:
        self.renderer = Renderer(WIDTH, HEIGHT, fog=(14, 20, 30), fog_start=12.0, fog_end=46.0)
        self.renderer.light = Light(
            direction=(-0.42, 0.80, -0.44),
            ambient=0.38,
            diffuse=0.68,
            sky=0.16,
            tint=(0.94, 0.96, 1.0),
        )
        self.renderer.bake(_build_courtyard(), tag="courtyard")
        self.buf = pygame.Surface((WIDTH, HEIGHT))

    def on_pause(self, ctx: App) -> None:
        self._set_capture(False)

    def on_exit(self, ctx: App) -> None:
        self._set_capture(False)
        if self.renderer is not None and hasattr(self.renderer, "release"):
            self.renderer.release()

    def _set_capture(self, on: bool) -> None:
        self.captured = bool(on) and not self.headless_check
        pygame.event.set_grab(self.captured)
        pygame.mouse.set_visible(not self.captured)

    def handle(self, ctx: App, events) -> bool:
        for ev in events:
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                self._set_capture(False)
                self.stack.push(PauseOverlay(self.theme))
                return True
            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                self._set_capture(True)
                return True
            if ev.type == pygame.MOUSEMOTION and self.captured:
                dx, dy = ev.rel
                self.yaw = (self.yaw + dx * 0.18) % 360.0
                self.pitch = max(-68.0, min(68.0, self.pitch - dy * 0.16))
        return False

    def fixed_update(self, ctx: App, dt: float) -> None:
        self.time_s += dt
        keys = pygame.key.get_pressed()
        yr = math.radians(self.yaw)
        fx, fz = math.sin(yr), math.cos(yr)
        rx, rz = math.cos(yr), -math.sin(yr)
        mx = mz = 0.0
        if keys[pygame.K_w]:
            mx += fx
            mz += fz
        if keys[pygame.K_s]:
            mx -= fx
            mz -= fz
        if keys[pygame.K_d]:
            mx += rx
            mz += rz
        if keys[pygame.K_a]:
            mx -= rx
            mz -= rz
        mag = math.hypot(mx, mz)
        if mag > 1e-6:
            spd = 6.2 if keys[pygame.K_LSHIFT] else 4.0
            self.pos[0] = max(-12.6, min(12.6, self.pos[0] + (mx / mag) * spd * dt))
            self.pos[2] = max(-12.6, min(12.6, self.pos[2] + (mz / mag) * spd * dt))

    def draw(self, ctx: App, alpha: float) -> None:
        r = self.renderer
        yr = math.radians(self.yaw)
        pr = math.radians(self.pitch)
        cp = math.cos(pr)
        eye = (self.pos[0], self.pos[1], self.pos[2])
        tgt = (eye[0] + math.sin(yr) * cp * 10.0, eye[1] + math.sin(pr) * 10.0, eye[2] + math.cos(yr) * cp * 10.0)

        r.set_lights([
            {"pos": (0.0, 3.6, 8.8), "color": (255, 200, 128), "intensity": 1.35, "range": 14.0, "kind": "point"},
            {"pos": (0.0, 2.2, 4.0), "color": (120, 200, 255), "intensity": 0.65, "range": 10.0, "kind": "point"},
        ])
        r.set_pools([
            {"pos": (0.0, 0.0, 8.8), "range": 7.5, "color": (255, 186, 110), "intensity": 0.85, "hot": (255, 226, 168)},
        ])
        r.set_camera(eye, tgt, 68.0)
        r.begin()
        r.add_static()

        # Simple patrolling NPC
        npc_yaw = (self.time_s * 28.0) % 360.0
        npc_pos = (0.0, 0.0, 4.0)
        r.add_dynamic(_xform_verts(self._npc_mesh, rot_y(npc_yaw), npc_pos), self._npc_faces)
        r.add_blob_shadow(npc_pos, 0.45, 0.45, strength=0.40)

        r.flush(self.buf, bg=(14, 20, 30))
        ctx.screen.blit(self.buf, (0, 0))
        self._draw_hud(ctx.screen)

    def _draw_hud(self, surf: pygame.Surface) -> None:
        panel = self.theme.panel(440, 56, stripe=self.theme.c_terminal)
        surf.blit(panel, (18, 18))
        t1 = self.theme.font_terminal.render(T("game.title"), False, self.theme.c_white)
        t2 = self.theme.font_terminal_small.render(T("hud.fps_hint"), False, self.theme.c_terminal)
        surf.blit(t1, (32, 24))
        surf.blit(t2, (32, 46))
        cx, cy = WIDTH // 2, HEIGHT // 2
        pygame.draw.line(surf, self.theme.c_terminal, (cx - 6, cy), (cx + 6, cy), 1)
        pygame.draw.line(surf, self.theme.c_terminal, (cx, cy - 6), (cx, cy + 6), 1)
'''


_STARTER_3D_TPS = '''
class PlayScene(Scene):
    def __init__(self, theme: Theme, headless_check: bool = False) -> None:
        super().__init__("PLAY_3D_TPS")
        self.theme = theme
        self.headless_check = headless_check
        self.renderer = None
        self.buf = None
        self.pos = [0.0, 0.0, -4.5]
        self.body_yaw = 0.0
        self.cam_yaw = 0.0
        self.cam_pitch = -18.0
        self.gait_phase = 0.0
        self.moving = 0.0
        self.captured = False

    def on_enter(self, ctx: App) -> None:
        self.renderer = Renderer(WIDTH, HEIGHT, fog=(14, 20, 30), fog_start=14.0, fog_end=48.0)
        self.renderer.light = Light(
            direction=(-0.42, 0.80, -0.44),
            ambient=0.38,
            diffuse=0.68,
            sky=0.16,
            tint=(0.94, 0.96, 1.0),
        )
        self.renderer.bake(_build_courtyard(), tag="courtyard")
        self.buf = pygame.Surface((WIDTH, HEIGHT))

    def on_pause(self, ctx: App) -> None:
        self._set_capture(False)

    def on_exit(self, ctx: App) -> None:
        self._set_capture(False)
        if self.renderer is not None and hasattr(self.renderer, "release"):
            self.renderer.release()

    def _set_capture(self, on: bool) -> None:
        self.captured = bool(on) and not self.headless_check
        pygame.event.set_grab(self.captured)
        pygame.mouse.set_visible(not self.captured)

    def handle(self, ctx: App, events) -> bool:
        for ev in events:
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                self._set_capture(False)
                self.stack.push(PauseOverlay(self.theme))
                return True
            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                self._set_capture(True)
                return True
            if ev.type == pygame.MOUSEMOTION and self.captured:
                dx, dy = ev.rel
                self.cam_yaw = (self.cam_yaw + dx * 0.20) % 360.0
                self.cam_pitch = max(-42.0, min(14.0, self.cam_pitch - dy * 0.14))
        return False

    def fixed_update(self, ctx: App, dt: float) -> None:
        keys = pygame.key.get_pressed()
        yr = math.radians(self.cam_yaw)
        fx, fz = math.sin(yr), math.cos(yr)
        rx, rz = math.cos(yr), -math.sin(yr)
        mx = mz = 0.0
        if keys[pygame.K_w]:
            mx += fx
            mz += fz
        if keys[pygame.K_s]:
            mx -= fx
            mz -= fz
        if keys[pygame.K_d]:
            mx += rx
            mz += rz
        if keys[pygame.K_a]:
            mx -= rx
            mz -= rz
        mag = math.hypot(mx, mz)
        if mag > 1e-6:
            spd = 5.8 if keys[pygame.K_LSHIFT] else 3.8
            nx, nz = mx / mag, mz / mag
            self.pos[0] = max(-12.4, min(12.4, self.pos[0] + nx * spd * dt))
            self.pos[2] = max(-12.4, min(12.4, self.pos[2] + nz * spd * dt))
            self.body_yaw = math.degrees(math.atan2(nx, nz)) % 360.0
            self.gait_phase += dt * (11.0 if keys[pygame.K_LSHIFT] else 7.8)
            self.moving = min(1.0, self.moving + dt * 6.0)
        else:
            self.moving = max(0.0, self.moving - dt * 6.0)

    def draw(self, ctx: App, alpha: float) -> None:
        r = self.renderer
        yr = math.radians(self.cam_yaw)
        pr = math.radians(self.cam_pitch)
        dist = 3.8
        cp = math.cos(pr)
        pivot = (self.pos[0], 1.45, self.pos[2])
        eye = (
            pivot[0] - math.sin(yr) * cp * dist + math.cos(yr) * 0.45,
            max(0.6, pivot[1] - math.sin(pr) * dist),
            pivot[2] - math.cos(yr) * cp * dist - math.sin(yr) * 0.45,
        )
        tgt = (pivot[0] + math.sin(yr) * 4.0, pivot[1], pivot[2] + math.cos(yr) * 4.0)

        r.set_lights([
            {"pos": (0.0, 3.6, 8.8), "color": (255, 200, 128), "intensity": 1.35, "range": 14.0, "kind": "point"},
            {"pos": (self.pos[0], 2.4, self.pos[2]), "color": (160, 210, 255), "intensity": 0.45, "range": 6.0, "kind": "point"},
        ])
        r.set_pools([
            {"pos": (0.0, 0.0, 8.8), "range": 7.5, "color": (255, 186, 110), "intensity": 0.85, "hot": (255, 226, 168)},
        ])
        r.set_camera(eye, tgt, 64.0)
        r.begin()
        r.add_static()

        actor = _build_blocky_actor(self.gait_phase, self.moving, coat=(52, 88, 74))
        p_pos = (self.pos[0], 0.0, self.pos[2])
        r.add_dynamic(_xform_verts(actor, rot_y(self.body_yaw), p_pos), _faces_dyn(actor))
        r.add_blob_shadow(p_pos, 0.45, 0.45, strength=0.40)

        r.flush(self.buf, bg=(14, 20, 30))
        ctx.screen.blit(self.buf, (0, 0))
        self._draw_hud(ctx.screen)

    def _draw_hud(self, surf: pygame.Surface) -> None:
        panel = self.theme.panel(420, 56, stripe=self.theme.c_terminal)
        surf.blit(panel, (18, 18))
        t1 = self.theme.font_terminal.render(T("game.title"), False, self.theme.c_white)
        t2 = self.theme.font_terminal_small.render(T("hud.tps_hint"), False, self.theme.c_terminal)
        surf.blit(t1, (32, 24))
        surf.blit(t2, (32, 46))
'''


_STARTER_2D = '''
class PlayScene(Scene):
    def __init__(self, theme: Theme, headless_check: bool = False) -> None:
        super().__init__("PLAY_2D")
        self.theme = theme
        self.headless_check = headless_check
        self.px = 500.0
        self.py = 350.0
        self.cam_x = 0.0
        self.cam_y = 0.0
        self.world_w = 1600
        self.world_h = 1200
        self.walls = [
            pygame.Rect(240, 220, 180, 40),
            pygame.Rect(780, 340, 50, 260),
            pygame.Rect(420, 680, 320, 44),
        ]

    def handle(self, ctx: App, events) -> bool:
        for ev in events:
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                self.stack.push(PauseOverlay(self.theme))
                return True
        return False

    def fixed_update(self, ctx: App, dt: float) -> None:
        keys = pygame.key.get_pressed()
        dx = float(keys[pygame.K_d]) - float(keys[pygame.K_a])
        dy = float(keys[pygame.K_s]) - float(keys[pygame.K_w])
        mag = math.hypot(dx, dy)
        if mag > 1e-6:
            spd = 340.0 if keys[pygame.K_LSHIFT] else 220.0
            nx = self.px + (dx / mag) * spd * dt
            ny = self.py + (dy / mag) * spd * dt
            box_x = pygame.Rect(int(nx - 14), int(self.py - 14), 28, 28)
            if not any(box_x.colliderect(w) for w in self.walls):
                self.px = max(24.0, min(self.world_w - 24.0, nx))
            box_y = pygame.Rect(int(self.px - 14), int(ny - 14), 28, 28)
            if not any(box_y.colliderect(w) for w in self.walls):
                self.py = max(24.0, min(self.world_h - 24.0, ny))
        self.cam_x = max(0.0, min(self.world_w - WIDTH, self.px - WIDTH * 0.5))
        self.cam_y = max(0.0, min(self.world_h - HEIGHT, self.py - HEIGHT * 0.5))

    def draw(self, ctx: App, alpha: float) -> None:
        surf = ctx.screen
        surf.fill((18, 24, 28))
        ox, oy = int(self.cam_x), int(self.cam_y)
        for gx in range(0, self.world_w + 1, 64):
            pygame.draw.line(surf, (28, 36, 42), (gx - ox, -oy), (gx - ox, self.world_h - oy), 1)
        for gy in range(0, self.world_h + 1, 64):
            pygame.draw.line(surf, (28, 36, 42), (-ox, gy - oy), (self.world_w - ox, gy - oy), 1)
        for w in self.walls:
            r = w.move(-ox, -oy)
            pygame.draw.rect(surf, (76, 86, 94), r)
            pygame.draw.rect(surf, (118, 134, 146), r, 2)
        pygame.draw.circle(surf, self.theme.c_terminal, (int(self.px - ox), int(self.py - oy)), 14)
        panel = self.theme.panel(400, 56, stripe=self.theme.c_terminal)
        surf.blit(panel, (18, 18))
        t1 = self.theme.font_terminal.render(T("game.title"), False, self.theme.c_white)
        t2 = self.theme.font_terminal_small.render(T("hud.2d_hint"), False, self.theme.c_terminal)
        surf.blit(t1, (32, 24))
        surf.blit(t2, (32, 46))
'''


_STARTER_RUNNER = '''

class _GameHost:
    def __init__(self, app: App, stack: SceneStack, headless_check: bool) -> None:
        self.app = app
        self.stack = stack
        self.headless_check = headless_check
        self.done = False
        self.frames = 0
        self.pacer = _make_pacer()
        self.pg_clock = pygame.time.Clock()

    def frame(self) -> None:
        if self.headless_check:
            dt_real = 1.0 / 60.0
        elif self.pacer is not None:
            dt_real = min(self.pacer.wait(), 0.05)
        else:
            dt_real = min(self.pg_clock.tick(60) / 1000.0, 0.05)

        events = pygame.event.get()
        for ev in events:
            if ev.type == pygame.QUIT:
                self.done = True
                return
        self.stack.handle(events)
        for dt in self.app.clock.steps(dt_real):
            self.stack.fixed_update(dt)
            self.app.events.flush()
        self.stack.update(dt_real)
        self.stack.draw(self.app.clock.alpha)
        pygame.display.flip()
        self.frames += 1
        if self.headless_check and self.frames >= 3:
            self.done = True


def run(headless_check: bool = False) -> int:
    load_strings(ROOT / "src" / "game" / "content" / "strings" / "en.json")
    settings = Settings({"width": WIDTH, "height": HEIGHT, "window_title": PROJECT_TITLE})
    app = App(settings).boot(open_display=True, display_size=(WIDTH, HEIGHT))
    theme = _make_theme()
    stack = SceneStack(ctx=app, log=app.log)
    play_scene = PlayScene(theme, headless_check=headless_check)
    stack.push(play_scene)
    host = _GameHost(app, stack, headless_check=headless_check)
    try:
        app.run_scene(host)
        if headless_check:
            rend = getattr(play_scene, "renderer", None)
            cpu_sprites = getattr(rend, "stats", {}).get("cpu_sprites", 0) if rend is not None else 0
            assert cpu_sprites == 0, f"expected cpu_sprites == 0, got {cpu_sprites}"
            print(f"VERIFY_PLAY: OK (frames={host.frames}, cpu_sprites={cpu_sprites}, t={now_s():.3f}s)")
    finally:
        stack.clear()
        app.shutdown()
    return 0
'''


def render_starter_game_py(project_name: str, template: str) -> str:
    safe_name = project_name.replace("\\", "\\\\").replace('"', '\\"')
    head = _STARTER_COMMON.replace("__PROJECT_NAME__", safe_name)
    if template == "3d_fps":
        body = _STARTER_3D_SHARED + _STARTER_3D_FPS
    elif template == "3d_tps":
        body = _STARTER_3D_SHARED + _STARTER_3D_TPS
    else:
        body = _STARTER_2D
    return head + body + _STARTER_RUNNER


def render_verify_py(template: str, kits: list[str], include_net: bool) -> str:
    kit_checks = []
    if "pacer" in kits:
        kit_checks.extend(["rpe6_kits.frame_pacer", "rpe6_kits.perf_governor"])
    if "fire" in kits:
        kit_checks.append("rpe6_kits.fire3d")
    if "ragdoll" in kits:
        kit_checks.append("rpe6_kits.death3d")
    if include_net:
        kit_checks.extend(["core.fixedstep", "net.protocol", "net.udp_punch", "net.discovery", "net.match"])
    kit_list = repr(kit_checks)
    is_3d = template in ("3d_fps", "3d_tps")
    return f'''"""verify.py - one-command health check for this RPE6 project.

Run after any edit:
    python verify.py
"""
from __future__ import annotations

import ast
import compileall
import importlib
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
KIT_MODULES = {kit_list}
IS_3D = {is_3d!r}


def check_compile() -> None:
    ok = compileall.compile_dir(str(SRC), quiet=1) and compileall.compile_file(str(ROOT / "play.py"), quiet=1)
    if not ok:
        raise SystemExit("FAIL: syntax error during compileall")
    print("[OK] compileall")


def check_engine_purity() -> None:
    bad = []
    for p in (SRC / "engine").rglob("*.py"):
        tree = ast.parse(p.read_text(encoding="utf-8-sig"), filename=str(p))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    if a.name == "game" or a.name.startswith("game."):
                        bad.append(f"{{p.relative_to(ROOT)}}:{{node.lineno}} imports {{a.name}}")
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                if node.module == "game" or node.module.startswith("game."):
                    bad.append(f"{{p.relative_to(ROOT)}}:{{node.lineno}} imports {{node.module}}")
    if bad:
        raise SystemExit("FAIL: engine purity violation:\\n  " + "\\n  ".join(bad))
    print("[OK] engine purity (0 game imports inside src/engine)")


def check_kits() -> None:
    if str(SRC) not in sys.path:
        sys.path.insert(0, str(SRC))
    for mod in KIT_MODULES:
        importlib.import_module(mod)
    print(f"[OK] kit imports ({{len(KIT_MODULES)}} verified)")


def check_headless_boot() -> None:
    env = dict(os.environ)
    env["SDL_VIDEODRIVER"] = "dummy"
    env["SDL_AUDIODRIVER"] = "dummy"
    runs = [["--headless-check", "--software"]] if IS_3D else [["--headless-check"]]
    if IS_3D:
        runs.append(["--headless-check"])
    for extra in runs:
        res = subprocess.run(
            [sys.executable, str(ROOT / "play.py"), *extra],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if res.returncode != 0:
            raise SystemExit(
                f"FAIL: play.py {{' '.join(extra)}} exited {{res.returncode}}\\n"
                f"{{res.stdout}}{{res.stderr}}"
            )
    print(f"[OK] headless boot & render ({{len(runs)}} backend pass(es))")


def main() -> int:
    check_compile()
    check_engine_purity()
    check_kits()
    check_headless_boot()
    print("RPE6 PROJECT VERIFY: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


def render_agents_md(project_name: str, template: str, kits: list[str], include_net: bool) -> str:
    extras = []
    if "pacer" in kits:
        extras.append("- `src/rpe6_kits/frame_pacer.py` & `perf_governor.py` — smooth 60 Hz frame pacing & auto-performance governor")
    if "fire" in kits:
        extras.append("- `src/rpe6_kits/fire3d.py` — GPU-native 3D/2.5D procedural fire, smoke, embers & halos")
    if "ragdoll" in kits:
        extras.append("- `src/rpe6_kits/death3d.py` — hit-context ragdoll physics & weapon drops")
    if include_net:
        extras.append("- `src/net/` + `src/core/fixedstep.py` — P2P UDP hole-punching, paced TCP wire, LAN discovery, room codes, telemetry")
    extras_block = "\n".join(extras) if extras else "- (core engine + engine3d only)"
    return (
        f"# AGENTS.md — {project_name} (RPE6 Standalone Project)\n\n"
        "You are building a brand-new game on top of the **RPE6 Engine** (`src/engine/` + `src/engine3d/`).\n\n"
        "## Folder Rules (Always Follow)\n"
        "1. **Put all new game code inside `src/game/`.** Do not hardcode game-specific logic inside `src/engine/`.\n"
        "2. **Use public engine facades only:** import `engine.core`, `engine.scene`, `engine.ui`, `engine.text`, "
        "`engine.audio`, `engine.ai`, `engine.collision`, `engine.world`, `engine.render2d`, `engine.render3d`, "
        "`engine.timeline`, `engine.dialogue`, `engine.level`, `engine.input`, `engine.save`, `engine.assets` — "
        "never private `_` submodules.\n"
        "3. **Read `ENGINE_MAP.md` before calling any engine API.** Never guess method names, signatures, or coordinate signs.\n"
        "4. **3D / GL Rules:**\n"
        "   - Left-handed coordinates in metres: `+X` right, `+Y` up, `+Z` forward.\n"
        "   - `rot_y(+deg)` turns `+Z` toward `+X`; `rot_x(+deg)` tips `+Y` toward `+Z`.\n"
        "   - `Renderer.begin()` resets per-frame state (`char_pop`, `tex_scale`, `wetness`, `height_fog`, `volumetrics`, etc.) — configure them *after* `begin()`.\n"
        "   - Keep `cpu_sprites == 0` on `GLRenderer` (never queue unbatched CPU sprite callbacks; they force SDR and disable bloom).\n"
        "   - Always load images via `engine.assets.load_image` and read time via `engine.core.now_ms()` / `now_s()`.\n"
        "5. **Verify every change:** run `python verify.py` from the project root before finishing.\n\n"
        f"## Starter Template\n- `{template}` (entry: `play.py` -> `src/game/main.py`)\n\n"
        "## Bundled RPE6 Kits\n"
        f"{extras_block}\n"
    )


def _public_exports(path: Path) -> list[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    except SyntaxError:
        return []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id == "__all__" and isinstance(node.value, (ast.List, ast.Tuple)):
                    vals = [elt.value for elt in node.value.elts if isinstance(elt, ast.Constant) and isinstance(elt.value, str)]
                    if vals:
                        return vals
    names = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not node.name.startswith("_"):
            names.append(node.name)
    return names[:16]


def render_engine_map_md(project_dir: Path, project_name: str, kits: list[str], include_net: bool) -> str:
    src = project_dir / "src"
    lines = [
        f"# ENGINE_MAP.md — RPE6 Reference for {project_name}",
        "",
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}  |  Zero-guesswork API index of the engine shipped in this folder.",
        "",
        "## 1. Quick Start",
        "- Run the game: `python play.py` (or `Play Game.bat`)",
        "- Self-test: `python verify.py`",
        "- Entry point: `play.py` -> `src/game/main.py` (`App` + `SceneStack`)",
        "- Strings file: `src/game/content/strings/en.json` via `engine.text.T(\"key\")`",
        "",
        "## 2. 3D Coordinate & GL Contracts (`src/engine3d/`)",
        "- **Axes (left-handed, metres):** `+X` right, `+Y` up, `+Z` forward.",
        "- **Rotations:** `rot_y(+deg)` turns `+Z` toward `+X`; `rot_x(+deg)` tips `+Y` toward `+Z`; `rot_z(+deg)` swings `-Y` toward `+X`.",
        "- **Renderer frame order:** `set_lights()` -> `set_pools()` -> `set_camera(pos, target, fov, roll=0.0)` -> `begin()` -> `add_static()` / `add_dynamic(wverts, faces)` / `add_humanoid(...)` / `add_blob_shadow(...)` -> `flush(surface, bg=...)`.",
        "- **Lamp pools (`set_pools`):** dicts `{pos, range, color, intensity, hot}` where `color` and optional `hot` are RGB 3-tuples.",
        "- **Face conversion:** `Mesh.faces` has 5 items `(idx, col, layer, double, emissive)`. `add_dynamic` expects 6+ items: `[(f[0], f[1], f[2], f[3], None, f[4]) for f in mesh.faces]`.",
        "- **Layers:** `0` ground, `1` decal, `2` solid, `6` FX glows. Avoid layer 3 for world geometry (paints over walls on GL).",
        "- **Textures:** `from engine3d.textures import tex` reads `assets/tex3d/<name>.png` and falls back to flat RGB if absent.",
        "",
        "## 3. Core Engine Packages (`src/engine/`)",
        "| Package | Key Public Symbols |",
        "|---|---|",
    ]
    engine_dir = src / "engine"
    if engine_dir.is_dir():
        for pkg in sorted(p for p in engine_dir.iterdir() if p.is_dir() and (p / "__init__.py").exists()):
            syms = _public_exports(pkg / "__init__.py")
            if not syms:
                for sub in sorted(pkg.glob("*.py")):
                    if sub.name != "__init__.py":
                        syms.extend(_public_exports(sub)[:4])
            preview = ", ".join(f"`{s}`" for s in syms[:14])
            if len(syms) > 14:
                preview += f", … (+{len(syms) - 14})"
            lines.append(f"| `engine.{pkg.name}` | {preview} |")

    lines.extend([
        "",
        "## 4. 3D Engine Modules (`src/engine3d/`)",
        "| Module | Key Public Symbols |",
        "|---|---|",
    ])
    e3d_dir = src / "engine3d"
    if e3d_dir.is_dir():
        for mod in sorted(e3d_dir.glob("*.py")):
            if mod.name.startswith("_"):
                continue
            syms = _public_exports(mod)
            preview = ", ".join(f"`{s}`" for s in syms[:12])
            lines.append(f"| `engine3d.{mod.stem}` | {preview} |")

    kits_dir = src / "rpe6_kits"
    if kits_dir.is_dir():
        kit_mods = [m for m in sorted(kits_dir.glob("*.py")) if not m.name.startswith("_")]
        if kit_mods:
            lines.extend([
                "",
                "## 5. Bundled RPE6 Kits (`src/rpe6_kits/`)",
                "| Module | Key Public Symbols |",
                "|---|---|",
            ])
            for mod in kit_mods:
                syms = _public_exports(mod)
                preview = ", ".join(f"`{s}`" for s in syms[:12])
                lines.append(f"| `rpe6_kits.{mod.stem}` | {preview} |")

    if include_net and (src / "net").is_dir():
        lines.extend([
            "",
            "## 6. Multiplayer Netcode (`src/net/` + `src/core/fixedstep.py`)",
            "| Module | Key Public Symbols |",
            "|---|---|",
        ])
        for mod in sorted((src / "net").glob("*.py")):
            if mod.name.startswith("_"):
                continue
            syms = _public_exports(mod)
            preview = ", ".join(f"`{s}`" for s in syms[:10])
            lines.append(f"| `net.{mod.stem}` | {preview} |")

    tex_dir = project_dir / "assets" / "tex3d"
    if tex_dir.is_dir():
        tex_names = sorted(p.stem for p in tex_dir.glob("*.png") if not p.stem.endswith("_m"))
        if tex_names:
            lines.extend([
                "",
                "## Available 3D Textures (`assets/tex3d/`)",
                ", ".join(f"`{t}`" for t in tex_names),
            ])

    return "\n".join(lines) + "\n"


def render_ai_prompt(project_name: str, output_dir: Path) -> str:
    return (
        f"I am starting a brand-new game called '{project_name}' using my standalone RPE6 Engine "
        f"in folder: {output_dir}\n"
        "First, read AGENTS.md and ENGINE_MAP.md, then run `python verify.py` to confirm the starter project passes.\n"
        "Keep all new game code inside `src/game/` and do not break `src/engine/`.\n"
        "Here is the game I want us to build:\n"
        "[DESCRIBE YOUR GAME IDEA HERE]\n"
    )
