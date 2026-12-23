"""Local python-for-android recipe for an Android EGL + OpenGL ES 3.0 glcontext.

Upstream ``glcontext`` compiles desktop X11/GLX and defaults to ``libGL.so`` +
``EGL_OPENGL_API`` (none of which exist on Android). This self-contained recipe
builds ``glcontext`` 3.1.0 directly against Android's ``libEGL.so`` and
``libGLESv3.so``/``libGLESv2.so``, preserves SDL2's window EGL context across
``__enter__``/``__exit__``, and shims desktop-GL calls used by ModernGL 5.x.
"""
from os.path import join
import shutil

from pythonforandroid.recipe import CompiledComponentsPythonRecipe
from pythonforandroid.util import ensure_dir


class AndroidGLContextRecipe(CompiledComponentsPythonRecipe):
    version = "3.1.1"
    url = None

    name = "glcontext"
    site_packages_name = "glcontext"

    depends = ["python3", "setuptools"]
    need_stl_shared = True
    call_hostpython_via_targetpython = False
    install_in_hostpython = False

    def prebuild_arch(self, arch):
        super().prebuild_arch(arch)
        src_dir = join(self.get_recipe_dir(), "src")
        build_dir = self.get_build_dir(arch.arch)
        ensure_dir(build_dir)
        shutil.copytree(src_dir, build_dir, dirs_exist_ok=True)
        with open(join(build_dir, ".acaristan_egl_v2"), "w", encoding="utf-8") as fh:
            fh.write("pbo-mapbufferrange-v2\n")

    def get_recipe_env(self, arch):
        env = super().get_recipe_env(arch)
        cflags = env.get("CFLAGS", "")
        if "-O3" not in cflags:
            env["CFLAGS"] = f"{cflags} -O3".strip()
        cxxflags = env.get("CXXFLAGS", "")
        if "-std=c++17" not in cxxflags:
            env["CXXFLAGS"] = f"{cxxflags} -std=c++17 -O3 -fpermissive".strip()
        env["OPT"] = "-DNDEBUG -O3"
        return env


recipe = AndroidGLContextRecipe()
