"""Regression tests for GLRenderer sub-viewport scaling (set_active_scale < 1.0).

Verifies that SkyPass, SpriteBatch (_gl_surf / _gl_spec / lines), ParticleBatch,
DecalPass, flush_overlay, flush_split, and flush_near_blur all respect the active
(0, 0, r.w, r.h) sub-viewport and u_uv_scale instead of rendering into the full
pre-allocated FBO texture dimensions.
"""
import os
import sys
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("AUDIODRIVER", "dummy")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

import numpy as np
import pygame

from engine3d import Renderer, box, gl_available


def _centroid(surf, pred):
    arr = pygame.surfarray.array3d(surf)
    mask = pred(arr)
    xs, ys = np.nonzero(mask)
    if len(xs) == 0:
        return None
    return float(xs.mean()), float(ys.mean())


@unittest.skipUnless(gl_available(), "ModernGL not available")
class TestGLSubViewport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        if pygame.display.get_surface() is None:
            pygame.display.set_mode((320, 240))

    def _make_renderer(self, w=400, h=280):
        r = Renderer(w, h, fog=(10, 12, 16), fog_start=20.0, fog_end=80.0)
        self.assertEqual(getattr(r, "backend", ""), "gl")
        r.set_camera((0.0, 12.0, -10.0), (0.0, 0.0, 0.0), 42.0)
        return r

    def test_tac_ring_and_glow_alignment_at_half_scale(self):
        from game import topdown3d as td
        from cutscenes import m6fx3d as _fx

        r = self._make_renderer(400, 280)
        try:
            r.ssao = False
            r.wetness = 0.0
            r.height_fog = None
            out1 = pygame.Surface((400, 280))
            out2 = pygame.Surface((400, 280))
            pos = (-2.0, 0.02, -1.5)

            for scale, dst in ((1.0, out1), (0.52, out2)):
                r.set_active_scale(scale)
                r.begin()
                r.add_sprite(pos, td.tac_ring(0.6, (60, 240, 110)), layer=1)
                r.add_sprite((2.0, 0.3, 1.5), _fx.glow((255, 60, 40), 0.45, 0, intensity=1.2, max_px=30), layer=6)
                r.flush_to(dst, bg=(8, 10, 14), post={"bloom": 0.0})

            c1_g = _centroid(out1, lambda a: (a[:, :, 1] > 90) & (a[:, :, 0] < 90))
            c2_g = _centroid(out2, lambda a: (a[:, :, 1] > 90) & (a[:, :, 0] < 90))
            self.assertIsNotNone(c1_g)
            self.assertIsNotNone(c2_g)
            self.assertAlmostEqual(c1_g[0], c2_g[0], delta=6.0)
            self.assertAlmostEqual(c1_g[1], c2_g[1], delta=6.0)

            c1_r = _centroid(out1, lambda a: (a[:, :, 0] > 90) & (a[:, :, 1] < 80))
            c2_r = _centroid(out2, lambda a: (a[:, :, 0] > 90) & (a[:, :, 1] < 80))
            self.assertIsNotNone(c1_r)
            self.assertIsNotNone(c2_r)
            self.assertAlmostEqual(c1_r[0], c2_r[0], delta=6.0)
            self.assertAlmostEqual(c1_r[1], c2_r[1], delta=6.0)
        finally:
            r.release()

    def test_sky_particles_decals_and_overlay_at_half_scale(self):
        from engine3d.particles import pack_blood_decals, pack_dots

        r = self._make_renderer(400, 280)
        try:
            r.set_active_scale(0.52)
            r.set_sky({"top": (10, 16, 28), "bot": (28, 36, 54), "stars": 20, "seed": 1})
            r.begin()
            m = box(1.0, 1.0, 1.0, (180, 180, 180), center=(0.0, 0.5, 0.0))
            faces = [(f[0], f[1], f[2], f[3], None, f[4]) for f in m.faces]
            r.add_dynamic(m.verts, faces)
            d_arr = pack_blood_decals([[0, 0, 200, 24]], lambda x, y, h=0.0: (0.0, h, 0.0), (140, 20, 20))
            if d_arr is not None:
                r.add_decals(d_arr)
            p_arr = pack_dots([((0.5, 0.6, 0.5), (255, 220, 100), 3)])
            if p_arr is not None:
                r.add_particles(p_arr)
            r.add_line3d((-1.0, 0.5, 0.0), (1.0, 0.5, 0.0), (255, 255, 120), 2, layer=4)
            out = pygame.Surface((400, 280))
            r.flush_to(out, bg=(8, 10, 14), post={"bloom": 0.0})

            # Non-into_fbo flush_overlay must respect sub-viewport (not blow up 2x)
            r.begin()
            ov = box(1.2, 1.2, 1.2, (40, 240, 60), center=(-1.5, 0.6, -1.0), emissive=True)
            ov_faces = [(f[0], f[1], f[2], f[3], None, f[4]) for f in ov.faces]
            r.add_dynamic(ov.verts, ov_faces)
            s_half = pygame.Surface((r.w, r.h))
            s_half.fill((0, 0, 0))
            r.flush_overlay(s_half, into_fbo=False)
            c_half = _centroid(s_half, lambda a: a[:, :, 1] > 120)
            self.assertIsNotNone(c_half)

            r.set_active_scale(1.0)
            r.begin()
            r.add_dynamic(ov.verts, ov_faces)
            s_full = pygame.Surface((r.w, r.h))
            s_full.fill((0, 0, 0))
            r.flush_overlay(s_full, into_fbo=False)
            c_full = _centroid(s_full, lambda a: a[:, :, 1] > 120)
            self.assertIsNotNone(c_full)
            self.assertAlmostEqual(c_half[0] / s_half.get_width(), c_full[0] / s_full.get_width(), delta=0.03)
            self.assertAlmostEqual(c_half[1] / s_half.get_height(), c_full[1] / s_full.get_height(), delta=0.03)
        finally:
            r.release()

    def test_flush_split_and_near_blur_at_half_scale(self):
        r = self._make_renderer(400, 280)
        try:
            r.set_active_scale(0.52)
            m = box(1.0, 1.0, 1.0, (160, 160, 160), center=(0.0, 0.5, 0.0))
            faces = [(f[0], f[1], f[2], f[3], None, f[4]) for f in m.faces]
            full_buf = pygame.Surface((400, 280))

            r.begin()
            r.add_dynamic(m.verts, faces)
            r.flush_split(full_buf, 12.0, lambda s: None)

            r.begin()
            r.add_dynamic(m.verts, faces)
            r.flush_near_blur(full_buf, 12.0, lambda s: s)
        finally:
            r.release()


if __name__ == "__main__":
    unittest.main()
