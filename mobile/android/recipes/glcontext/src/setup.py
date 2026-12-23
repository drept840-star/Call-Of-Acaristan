from setuptools import Extension, setup

egl = Extension(
    name="glcontext.egl",
    sources=["glcontext/egl.cpp"],
    libraries=["dl"],
    extra_compile_args=["-std=c++17", "-O3", "-fpermissive"],
)

setup(
    name="glcontext",
    version="3.1.0",
    description="Android EGL + OpenGL ES 3.0 backend for ModernGL",
    packages=["glcontext"],
    ext_modules=[egl],
)
