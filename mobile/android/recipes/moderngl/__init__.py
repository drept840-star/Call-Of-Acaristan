"""Local python-for-android recipe for ModernGL 5.13.0 on Android ARM64.

ModernGL loads all OpenGL entry points dynamically through ``glcontext``, so it
needs no desktop ``libGL.so`` link dependency. We build against NDK ``clang++``,
bundle ``libc++_shared.so`` via ``need_stl_shared = True``, and strip
``install_requires`` in ``setup.py`` so setuptools uses our local Android
``glcontext`` recipe rather than fetching desktop ``glcontext`` from PyPI.
"""
from os.path import isfile, join
import re

from pythonforandroid.recipe import CompiledComponentsPythonRecipe
from pythonforandroid.toolchain import current_directory


class ModernGLRecipe(CompiledComponentsPythonRecipe):
    version = "5.13.0"
    url = "https://files.pythonhosted.org/packages/source/m/moderngl/moderngl-{version}.tar.gz"

    name = "moderngl"
    site_packages_name = "moderngl"

    depends = ["python3", "setuptools", "glcontext"]
    need_stl_shared = True
    call_hostpython_via_targetpython = False
    install_in_hostpython = False

    def prebuild_arch(self, arch):
        super().prebuild_arch(arch)
        with current_directory(self.get_build_dir(arch.arch)):
            if isfile("setup.py"):
                with open("setup.py", encoding="utf-8") as fh:
                    text = fh.read()
                patched = re.sub(
                    r"install_requires\s*=\s*\[[^\]]*\]",
                    "install_requires=[]",
                    text,
                )
                if patched != text:
                    with open("setup.py", "w", encoding="utf-8") as fh:
                        fh.write(patched)

    def get_recipe_env(self, arch):
        env = super().get_recipe_env(arch)
        cflags = env.get("CFLAGS", "")
        if "-O3" not in cflags:
            env["CFLAGS"] = f"{cflags} -O3".strip()
        cxxflags = env.get("CXXFLAGS", "")
        extra_cxx = "-O3 -fpermissive -Wno-narrowing -Wno-write-strings"
        if "-fpermissive" not in cxxflags:
            env["CXXFLAGS"] = f"{cxxflags} {extra_cxx}".strip()
        env["OPT"] = "-DNDEBUG -O3"
        return env


recipe = ModernGLRecipe()
