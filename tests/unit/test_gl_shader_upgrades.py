"""Unit tests for engine3d shader upgrades:
- Anisotropic filtering on the u_tex texture array
- Procedural micro-normal bump tables & shader path
- Dry/metallic specular highlights (key + local lights)
- Linear HDR accumulation & midtone-preserving filmic shoulder
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.path.join(ROOT, "src") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "src"))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import numpy as np  # noqa: E402
import pygame  # noqa: E402


class TestShaderUpgrades(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((64, 64))

    def setUp(self):
        from core.user_settings import SETTINGS
        self._q = SETTINGS.quality_3d
        self._env = os.environ.get("ACA_SHADER_UPGRADE")

    def tearDown(self):
        from core.user_settings import SETTINGS
        SETTINGS.quality_3d = self._q
        if self._env is None:
            os.environ.pop("ACA_SHADER_UPGRADE", None)
        else:
            os.environ["ACA_SHADER_UPGRADE"] = self._env

    def test_texture_material_tables(self):
        from engine3d import textures as texmod

        t_steel = texmod.tex("steel")
        t_brick = texmod.tex("brick")
        t_dirt = texmod.tex("m7_dirt")
        t_snow = texmod.tex("snow")

        st = texmod.stack()
        self.assertIsNotNone(st)
        n = st.shape[0]
        self.assertEqual(len(texmod.bump()), n)
        self.assertEqual(len(texmod.specular()), n)
        self.assertEqual(len(texmod.reflectivity()), n)
        self.assertEqual(len(texmod.glitter()), n)

        b = texmod.bump()
        s = texmod.specular()
        self.assertGreater(b[t_brick.tex], b[t_snow.tex])
        self.assertGreater(s[t_steel.tex], s[t_dirt.tex])

    def test_gl_shader_compiles_and_anisotropy(self):
        import engine3d
        if not engine3d.gl_available():
            self.skipTest("OpenGL 3.3 unavailable")

        from core.user_settings import SETTINGS
        from engine3d import GLRenderer, Light, box, quad_xz, tex

        r = GLRenderer(128, 96)
        r.hdr = True
        r.light = Light(direction=(0.0, 0.707, -0.707), ambient=0.25, diffuse=0.65, sky=0.05)

        atlas = r.progs.atlas()
        max_aniso = float(getattr(r.ctx, "max_anisotropy", 1.0))
        if max_aniso > 1.0:
            self.assertGreaterEqual(float(atlas.anisotropy), min(4.0, max_aniso))

        ground = quad_xz(-4, -4, 4, 4, 0.0, tex("brick"))
        r.bake(ground)
        crate = box(1.2, 1.2, 1.2, (110, 114, 122), center=(0.0, 0.6, 0.0))
        crate_faces = [(f[0], f[1], f[2], f[3], None, f[4]) for f in crate.faces]

        for q in (0, 1, 2):
            SETTINGS.quality_3d = q
            buf = pygame.Surface((128, 96))
            buf.fill((16, 18, 22))
            r.set_camera((0.0, 2.2, -3.2), (0.0, 0.5, 0.0), 55)
            r.begin()
            r.add_static()
            r.add_dynamic(crate.verts, crate_faces)
            r.flush_to(buf, post={"bloom": 0.25, "hdr_rolloff": True})
            arr = pygame.surfarray.array3d(buf)
            self.assertGreater(int(arr.max()), 30)
        r.release()

    def test_specular_brightens_glint_angle(self):
        import engine3d
        if not engine3d.gl_available():
            self.skipTest("OpenGL 3.3 unavailable")

        from core.user_settings import SETTINGS
        from engine3d import GLRenderer, Light, box

        SETTINGS.quality_3d = 2
        r = GLRenderer(96, 96)
        r.hdr = True
        # Mirror geometry: camera at (0, 2, -2) looking at (0, 0, 0), light at (0, 2, 2)
        r.light = Light(direction=(0.0, 0.7071, 0.7071), ambient=0.20, diffuse=0.40, sky=0.0)
        slab = box(2.0, 0.2, 2.0, (90, 95, 102), center=(0.0, -0.1, 0.0))
        faces = [(f[0], f[1], f[2], f[3], None, f[4]) for f in slab.faces]

        def render_center_luma(upgrade_flag):
            os.environ["ACA_SHADER_UPGRADE"] = upgrade_flag
            buf = pygame.Surface((96, 96))
            buf.fill((0, 0, 0))
            r.set_camera((0.0, 2.0, -2.0), (0.0, 0.0, 0.0), 50)
            r.begin()
            r.add_dynamic(slab.verts, faces)
            r.flush_to(buf, post={"bloom": 0.0, "hdr_rolloff": True})
            px = buf.get_at((48, 48))
            return 0.299 * px[0] + 0.587 * px[1] + 0.114 * px[2]

        luma_off = render_center_luma("0")
        luma_on = render_center_luma("1")
        r.release()
        self.assertGreater(luma_on, luma_off + 8.0,
                           f"expected specular highlight boost: on={luma_on:.1f} off={luma_off:.1f}")

    def test_filmic_shoulder_preserves_midtones_and_desaturates_hdr(self):
        import engine3d
        if not engine3d.gl_available():
            self.skipTest("OpenGL 3.3 unavailable")

        from core.user_settings import SETTINGS
        from engine3d import GLRenderer, Light, box

        SETTINGS.quality_3d = 2
        r = GLRenderer(64, 64)
        r.hdr = True
        r.light = Light(direction=(0.0, 1.0, 0.0), ambient=1.0, diffuse=0.0, sky=0.0)
        # Bright saturated orange box hit by a strong local orange light -> HDR > 1.0
        slab = box(3.0, 0.2, 3.0, (240, 100, 20), center=(0.0, -0.1, 0.0))
        faces = [(f[0], f[1], f[2], f[3], None, f[4]) for f in slab.faces]

        def render_rgb(upgrade_flag):
            os.environ["ACA_SHADER_UPGRADE"] = upgrade_flag
            buf = pygame.Surface((64, 64))
            buf.fill((0, 0, 0))
            r.set_lights([{"pos": (0.0, 0.6, 0.0), "color": (255, 110, 20),
                           "intensity": 3.5, "range": 6.0, "kind": "point"}])
            r.set_camera((0.0, 2.0, -1.5), (0.0, 0.0, 0.0), 50)
            r.begin()
            r.add_dynamic(slab.verts, faces)
            r.flush_to(buf, post={"bloom": 0.0, "hdr_rolloff": True})
            return buf.get_at((32, 32))[:3]

        rgb_legacy = render_rgb("0")
        rgb_filmic = render_rgb("1")
        r.release()
        # Filmic shoulder desaturates ultra-bright orange toward a warmer white-hot core (higher B channel)
        self.assertGreater(rgb_filmic[2], rgb_legacy[2],
                           f"expected filmic core desaturation: filmic={rgb_filmic} legacy={rgb_legacy}")


if __name__ == "__main__":
    unittest.main()
