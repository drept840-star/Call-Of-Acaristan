#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <structmember.h>

#include <dlfcn.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include <EGL/egl.h>
#include <GLES3/gl3.h>

#ifndef EGL_OPENGL_ES3_BIT
#define EGL_OPENGL_ES3_BIT 0x00000040
#endif
#ifndef EGL_CONTEXT_CLIENT_VERSION
#define EGL_CONTEXT_CLIENT_VERSION 0x3098
#endif
#ifndef GL_MAP_READ_BIT
#define GL_MAP_READ_BIT 0x0001
#endif

// ── Dynamic EGL function pointers ──────────────────────────────────────────
typedef EGLDisplay (*PFN_eglGetDisplay)(EGLNativeDisplayType);
typedef EGLBoolean (*PFN_eglInitialize)(EGLDisplay, EGLint *, EGLint *);
typedef EGLBoolean (*PFN_eglBindAPI)(EGLenum);
typedef EGLBoolean (*PFN_eglChooseConfig)(EGLDisplay, const EGLint *, EGLConfig *, EGLint, EGLint *);
typedef EGLSurface (*PFN_eglCreatePbufferSurface)(EGLDisplay, EGLConfig, const EGLint *);
typedef EGLContext (*PFN_eglCreateContext)(EGLDisplay, EGLConfig, EGLContext, const EGLint *);
typedef EGLBoolean (*PFN_eglMakeCurrent)(EGLDisplay, EGLSurface, EGLSurface, EGLContext);
typedef EGLBoolean (*PFN_eglDestroyContext)(EGLDisplay, EGLContext);
typedef EGLBoolean (*PFN_eglDestroySurface)(EGLDisplay, EGLSurface);
typedef EGLDisplay (*PFN_eglGetCurrentDisplay)(void);
typedef EGLSurface (*PFN_eglGetCurrentSurface)(EGLint);
typedef EGLContext (*PFN_eglGetCurrentContext)(void);
typedef __eglMustCastToProperFunctionPointerType (*PFN_eglGetProcAddress)(const char *);

// ── Real GLES3 function pointers used by desktop->GLES3 shims ──────────────
typedef void (*PFN_glClearDepthf)(GLfloat);
typedef void (*PFN_glDepthRangef)(GLfloat, GLfloat);
typedef void (*PFN_glTexImage2D)(GLenum, GLint, GLint, GLsizei, GLsizei, GLint, GLenum, GLenum, const void *);
typedef void (*PFN_glTexParameteri)(GLenum, GLenum, GLint);
typedef void (*PFN_glTexParameteriv)(GLenum, GLenum, const GLint *);
typedef void (*PFN_glDrawBuffers)(GLsizei, const GLenum *);
typedef void (*PFN_glEnable)(GLenum);
typedef void (*PFN_glDisable)(GLenum);
typedef void (*PFN_glGetIntegerv)(GLenum, GLint *);
typedef void (*PFN_glUseProgram)(GLuint);
typedef void (*PFN_glUniform1i)(GLint, GLint);
typedef void (*PFN_glUniform1iv)(GLint, GLsizei, const GLint *);
typedef void (*PFN_glUniform2iv)(GLint, GLsizei, const GLint *);
typedef void (*PFN_glUniform3iv)(GLint, GLsizei, const GLint *);
typedef void (*PFN_glUniform4iv)(GLint, GLsizei, const GLint *);
typedef void (*PFN_glUniform1ui)(GLint, GLuint);
typedef void (*PFN_glUniform1uiv)(GLint, GLsizei, const GLuint *);
typedef void (*PFN_glUniform2uiv)(GLint, GLsizei, const GLuint *);
typedef void (*PFN_glUniform3uiv)(GLint, GLsizei, const GLuint *);
typedef void (*PFN_glUniform4uiv)(GLint, GLsizei, const GLuint *);
typedef void (*PFN_glUniform1f)(GLint, GLfloat);
typedef void (*PFN_glUniform1fv)(GLint, GLsizei, const GLfloat *);
typedef void (*PFN_glUniform2fv)(GLint, GLsizei, const GLfloat *);
typedef void (*PFN_glUniform3fv)(GLint, GLsizei, const GLfloat *);
typedef void (*PFN_glUniform4fv)(GLint, GLsizei, const GLfloat *);
typedef void (*PFN_glUniformMatrix2fv)(GLint, GLsizei, GLboolean, const GLfloat *);
typedef void (*PFN_glUniformMatrix3fv)(GLint, GLsizei, GLboolean, const GLfloat *);
typedef void (*PFN_glUniformMatrix4fv)(GLint, GLsizei, GLboolean, const GLfloat *);
typedef void *(*PFN_glMapBufferRange)(GLenum, GLintptr, GLsizeiptr, GLbitfield);
typedef GLboolean (*PFN_glUnmapBuffer)(GLenum);

static PFN_glClearDepthf g_glClearDepthf = nullptr;
static PFN_glDepthRangef g_glDepthRangef = nullptr;
static PFN_glTexImage2D g_glTexImage2D = nullptr;
static PFN_glTexParameteri g_glTexParameteri = nullptr;
static PFN_glTexParameteriv g_glTexParameteriv = nullptr;
static PFN_glDrawBuffers g_glDrawBuffers = nullptr;
static PFN_glEnable g_glEnable = nullptr;
static PFN_glDisable g_glDisable = nullptr;
static PFN_glGetIntegerv g_glGetIntegerv = nullptr;
static PFN_glUseProgram g_glUseProgram = nullptr;
static PFN_glUniform1i g_glUniform1i = nullptr;
static PFN_glUniform1iv g_glUniform1iv = nullptr;
static PFN_glUniform2iv g_glUniform2iv = nullptr;
static PFN_glUniform3iv g_glUniform3iv = nullptr;
static PFN_glUniform4iv g_glUniform4iv = nullptr;
static PFN_glUniform1ui g_glUniform1ui = nullptr;
static PFN_glUniform1uiv g_glUniform1uiv = nullptr;
static PFN_glUniform2uiv g_glUniform2uiv = nullptr;
static PFN_glUniform3uiv g_glUniform3uiv = nullptr;
static PFN_glUniform4uiv g_glUniform4uiv = nullptr;
static PFN_glUniform1f g_glUniform1f = nullptr;
static PFN_glUniform1fv g_glUniform1fv = nullptr;
static PFN_glUniform2fv g_glUniform2fv = nullptr;
static PFN_glUniform3fv g_glUniform3fv = nullptr;
static PFN_glUniform4fv g_glUniform4fv = nullptr;
static PFN_glUniformMatrix2fv g_glUniformMatrix2fv = nullptr;
static PFN_glUniformMatrix3fv g_glUniformMatrix3fv = nullptr;
static PFN_glUniformMatrix4fv g_glUniformMatrix4fv = nullptr;
static PFN_glMapBufferRange g_glMapBufferRange = nullptr;
static PFN_glUnmapBuffer g_glUnmapBuffer = nullptr;
static GLint g_cached_prog = -1;

// ── Desktop GL -> OpenGL ES 3.0 shims ──────────────────────────────────────
static void shim_glClearDepth(double d) {
    if (g_glClearDepthf) g_glClearDepthf(static_cast<GLfloat>(d));
}

static void shim_glDepthRange(double n, double f) {
    if (g_glDepthRangef) g_glDepthRangef(static_cast<GLfloat>(n), static_cast<GLfloat>(f));
}

static void shim_glTexImage2D(GLenum target, GLint level, GLint internalformat,
                              GLsizei width, GLsizei height, GLint border,
                              GLenum format, GLenum type, const void *pixels) {
    // OpenGL ES 3.0 rejects (GL_DEPTH_COMPONENT24, GL_DEPTH_COMPONENT, GL_FLOAT).
    if (format == GL_DEPTH_COMPONENT) {
        if (internalformat == GL_DEPTH_COMPONENT || internalformat == GL_DEPTH_COMPONENT24) {
            if (type == GL_FLOAT) {
                if (pixels == nullptr) {
                    internalformat = GL_DEPTH_COMPONENT24;
                    type = GL_UNSIGNED_INT;
                } else {
                    internalformat = GL_DEPTH_COMPONENT32F;
                }
            }
        }
    }
    if (g_glTexImage2D) {
        g_glTexImage2D(target, level, internalformat, width, height, border, format, type, pixels);
    }
}

static void shim_glTexParameteri(GLenum target, GLenum pname, GLint param) {
    // GL_CLAMP_TO_BORDER (0x812D) is absent in core GLES 3.0.
    if ((pname == GL_TEXTURE_WRAP_S || pname == GL_TEXTURE_WRAP_T || pname == GL_TEXTURE_WRAP_R)
        && param == 0x812D) {
        param = GL_CLAMP_TO_EDGE;
    }
    if (g_glTexParameteri) g_glTexParameteri(target, pname, param);
}

static void shim_glTexParameteriv(GLenum target, GLenum pname, const GLint *params) {
    // GL_TEXTURE_SWIZZLE_RGBA (0x8E46) does not exist in GLES 3.0; split into R/G/B/A.
    if (pname == 0x8E46 && params && g_glTexParameteri) {
        g_glTexParameteri(target, GL_TEXTURE_SWIZZLE_R, params[0]);
        g_glTexParameteri(target, GL_TEXTURE_SWIZZLE_G, params[1]);
        g_glTexParameteri(target, GL_TEXTURE_SWIZZLE_B, params[2]);
        g_glTexParameteri(target, GL_TEXTURE_SWIZZLE_A, params[3]);
        return;
    }
    if (g_glTexParameteriv) g_glTexParameteriv(target, pname, params);
}

static void shim_glDrawBuffer(GLenum buf) {
    if (g_glDrawBuffers) g_glDrawBuffers(1, &buf);
}

static bool is_desktop_only_cap(GLenum cap) {
    switch (cap) {
        case 0x8642: // GL_PROGRAM_POINT_SIZE
        case 0x884F: // GL_TEXTURE_CUBE_MAP_SEAMLESS
        case 0x8F9D: // GL_PRIMITIVE_RESTART
        case 0x809D: // GL_MULTISAMPLE
        case 0x0B20: // GL_LINE_SMOOTH
        case 0x0B41: // GL_POLYGON_SMOOTH
            return true;
        default:
            return false;
    }
}

static void shim_glEnable(GLenum cap) {
    if (!is_desktop_only_cap(cap) && g_glEnable) g_glEnable(cap);
}

static void shim_glDisable(GLenum cap) {
    if (!is_desktop_only_cap(cap) && g_glDisable) g_glDisable(cap);
}

static void shim_glUseProgram(GLuint prog) {
    if (g_glUseProgram) {
        g_glUseProgram(prog);
        g_cached_prog = static_cast<GLint>(prog);
    }
}

static void shim_glGetBufferSubData(GLenum target, GLintptr offset, GLsizeiptr size, void *data) {
    // OpenGL ES 3.0 lacks glGetBufferSubData; emulate with core glMapBufferRange
    // so ModernGL Buffer.read_into() works for async PBO readback on Android.
    if (!data || size <= 0 || !g_glMapBufferRange || !g_glUnmapBuffer) return;
    void *ptr = g_glMapBufferRange(target, offset, size, GL_MAP_READ_BIT);
    if (ptr) {
        memcpy(data, ptr, static_cast<size_t>(size));
        g_glUnmapBuffer(target);
    }
}

static void stub_glPolygonMode(GLenum, GLenum) {}
static void stub_glPointSize(GLfloat) {}
static void stub_glLogicOp(GLenum) {}
static void stub_glClampColor(GLenum, GLenum) {}
static void stub_glPrimitiveRestartIndex(GLuint) {}
static void stub_glProvokingVertex(GLenum) {}
static void stub_glBindFragDataLocation(GLuint, GLuint, const char *) {}

// ── ES 3.0-only fallbacks for glProgramUniform* (unused on ES 3.1/3.2) ─────
struct ScopedProg {
    GLint prev;
    bool switched;
    explicit ScopedProg(GLuint prog) : prev(0), switched(false) {
        if (g_glUseProgram) {
            if (g_cached_prog >= 0) {
                prev = g_cached_prog;
            } else if (g_glGetIntegerv) {
                g_glGetIntegerv(GL_CURRENT_PROGRAM, &prev);
                g_cached_prog = prev;
            }
            if (static_cast<GLuint>(prev) != prog) {
                g_glUseProgram(prog);
                g_cached_prog = static_cast<GLint>(prog);
                switched = true;
            }
        }
    }
    ~ScopedProg() {
        if (switched && g_glUseProgram) {
            g_glUseProgram(static_cast<GLuint>(prev));
            g_cached_prog = prev;
        }
    }
};

static void fb_glProgramUniform1i(GLuint p, GLint l, GLint v) {
    ScopedProg sp(p); if (g_glUniform1i) g_glUniform1i(l, v);
}
static void fb_glProgramUniform1iv(GLuint p, GLint l, GLsizei c, const GLint *v) {
    ScopedProg sp(p); if (g_glUniform1iv) g_glUniform1iv(l, c, v);
}
static void fb_glProgramUniform2iv(GLuint p, GLint l, GLsizei c, const GLint *v) {
    ScopedProg sp(p); if (g_glUniform2iv) g_glUniform2iv(l, c, v);
}
static void fb_glProgramUniform3iv(GLuint p, GLint l, GLsizei c, const GLint *v) {
    ScopedProg sp(p); if (g_glUniform3iv) g_glUniform3iv(l, c, v);
}
static void fb_glProgramUniform4iv(GLuint p, GLint l, GLsizei c, const GLint *v) {
    ScopedProg sp(p); if (g_glUniform4iv) g_glUniform4iv(l, c, v);
}
static void fb_glProgramUniform1ui(GLuint p, GLint l, GLuint v) {
    ScopedProg sp(p); if (g_glUniform1ui) g_glUniform1ui(l, v);
}
static void fb_glProgramUniform1uiv(GLuint p, GLint l, GLsizei c, const GLuint *v) {
    ScopedProg sp(p); if (g_glUniform1uiv) g_glUniform1uiv(l, c, v);
}
static void fb_glProgramUniform2uiv(GLuint p, GLint l, GLsizei c, const GLuint *v) {
    ScopedProg sp(p); if (g_glUniform2uiv) g_glUniform2uiv(l, c, v);
}
static void fb_glProgramUniform3uiv(GLuint p, GLint l, GLsizei c, const GLuint *v) {
    ScopedProg sp(p); if (g_glUniform3uiv) g_glUniform3uiv(l, c, v);
}
static void fb_glProgramUniform4uiv(GLuint p, GLint l, GLsizei c, const GLuint *v) {
    ScopedProg sp(p); if (g_glUniform4uiv) g_glUniform4uiv(l, c, v);
}
static void fb_glProgramUniform1f(GLuint p, GLint l, GLfloat v) {
    ScopedProg sp(p); if (g_glUniform1f) g_glUniform1f(l, v);
}
static void fb_glProgramUniform1fv(GLuint p, GLint l, GLsizei c, const GLfloat *v) {
    ScopedProg sp(p); if (g_glUniform1fv) g_glUniform1fv(l, c, v);
}
static void fb_glProgramUniform2fv(GLuint p, GLint l, GLsizei c, const GLfloat *v) {
    ScopedProg sp(p); if (g_glUniform2fv) g_glUniform2fv(l, c, v);
}
static void fb_glProgramUniform3fv(GLuint p, GLint l, GLsizei c, const GLfloat *v) {
    ScopedProg sp(p); if (g_glUniform3fv) g_glUniform3fv(l, c, v);
}
static void fb_glProgramUniform4fv(GLuint p, GLint l, GLsizei c, const GLfloat *v) {
    ScopedProg sp(p); if (g_glUniform4fv) g_glUniform4fv(l, c, v);
}
static void fb_glProgramUniformMatrix2fv(GLuint p, GLint l, GLsizei c, GLboolean t, const GLfloat *v) {
    ScopedProg sp(p); if (g_glUniformMatrix2fv) g_glUniformMatrix2fv(l, c, t, v);
}
static void fb_glProgramUniformMatrix3fv(GLuint p, GLint l, GLsizei c, GLboolean t, const GLfloat *v) {
    ScopedProg sp(p); if (g_glUniformMatrix3fv) g_glUniformMatrix3fv(l, c, t, v);
}
static void fb_glProgramUniformMatrix4fv(GLuint p, GLint l, GLsizei c, GLboolean t, const GLfloat *v) {
    ScopedProg sp(p); if (g_glUniformMatrix4fv) g_glUniformMatrix4fv(l, c, t, v);
}

struct GLContext {
    PyObject_HEAD
    void *libegl;
    void *libgl;
    EGLDisplay dpy;
    EGLSurface surf;
    EGLContext ctx;
    EGLDisplay prev_dpy;
    EGLSurface prev_draw;
    EGLSurface prev_read;
    EGLContext prev_ctx;
    int has_prev;
    char standalone;
    PFN_eglGetProcAddress m_eglGetProcAddress;
    PFN_eglMakeCurrent m_eglMakeCurrent;
    PFN_eglDestroyContext m_eglDestroyContext;
    PFN_eglDestroySurface m_eglDestroySurface;
    PFN_eglGetCurrentDisplay m_eglGetCurrentDisplay;
    PFN_eglGetCurrentSurface m_eglGetCurrentSurface;
    PFN_eglGetCurrentContext m_eglGetCurrentContext;
};

static PyTypeObject *GLContext_type = nullptr;

static void *raw_resolve(GLContext *self, const char *name) {
    void *proc = nullptr;
    if (self->libgl) {
        proc = dlsym(self->libgl, name);
    }
    if (!proc && self->m_eglGetProcAddress) {
        proc = reinterpret_cast<void *>(self->m_eglGetProcAddress(name));
    }
    return proc;
}

static void init_shim_targets(GLContext *self) {
    g_glClearDepthf = reinterpret_cast<PFN_glClearDepthf>(raw_resolve(self, "glClearDepthf"));
    g_glDepthRangef = reinterpret_cast<PFN_glDepthRangef>(raw_resolve(self, "glDepthRangef"));
    g_glTexImage2D = reinterpret_cast<PFN_glTexImage2D>(raw_resolve(self, "glTexImage2D"));
    g_glTexParameteri = reinterpret_cast<PFN_glTexParameteri>(raw_resolve(self, "glTexParameteri"));
    g_glTexParameteriv = reinterpret_cast<PFN_glTexParameteriv>(raw_resolve(self, "glTexParameteriv"));
    g_glDrawBuffers = reinterpret_cast<PFN_glDrawBuffers>(raw_resolve(self, "glDrawBuffers"));
    g_glEnable = reinterpret_cast<PFN_glEnable>(raw_resolve(self, "glEnable"));
    g_glDisable = reinterpret_cast<PFN_glDisable>(raw_resolve(self, "glDisable"));
    g_glGetIntegerv = reinterpret_cast<PFN_glGetIntegerv>(raw_resolve(self, "glGetIntegerv"));
    g_glUseProgram = reinterpret_cast<PFN_glUseProgram>(raw_resolve(self, "glUseProgram"));
    g_glUniform1i = reinterpret_cast<PFN_glUniform1i>(raw_resolve(self, "glUniform1i"));
    g_glUniform1iv = reinterpret_cast<PFN_glUniform1iv>(raw_resolve(self, "glUniform1iv"));
    g_glUniform2iv = reinterpret_cast<PFN_glUniform2iv>(raw_resolve(self, "glUniform2iv"));
    g_glUniform3iv = reinterpret_cast<PFN_glUniform3iv>(raw_resolve(self, "glUniform3iv"));
    g_glUniform4iv = reinterpret_cast<PFN_glUniform4iv>(raw_resolve(self, "glUniform4iv"));
    g_glUniform1ui = reinterpret_cast<PFN_glUniform1ui>(raw_resolve(self, "glUniform1ui"));
    g_glUniform1uiv = reinterpret_cast<PFN_glUniform1uiv>(raw_resolve(self, "glUniform1uiv"));
    g_glUniform2uiv = reinterpret_cast<PFN_glUniform2uiv>(raw_resolve(self, "glUniform2uiv"));
    g_glUniform3uiv = reinterpret_cast<PFN_glUniform3uiv>(raw_resolve(self, "glUniform3uiv"));
    g_glUniform4uiv = reinterpret_cast<PFN_glUniform4uiv>(raw_resolve(self, "glUniform4uiv"));
    g_glUniform1f = reinterpret_cast<PFN_glUniform1f>(raw_resolve(self, "glUniform1f"));
    g_glUniform1fv = reinterpret_cast<PFN_glUniform1fv>(raw_resolve(self, "glUniform1fv"));
    g_glUniform2fv = reinterpret_cast<PFN_glUniform2fv>(raw_resolve(self, "glUniform2fv"));
    g_glUniform3fv = reinterpret_cast<PFN_glUniform3fv>(raw_resolve(self, "glUniform3fv"));
    g_glUniform4fv = reinterpret_cast<PFN_glUniform4fv>(raw_resolve(self, "glUniform4fv"));
    g_glUniformMatrix2fv = reinterpret_cast<PFN_glUniformMatrix2fv>(raw_resolve(self, "glUniformMatrix2fv"));
    g_glUniformMatrix3fv = reinterpret_cast<PFN_glUniformMatrix3fv>(raw_resolve(self, "glUniformMatrix3fv"));
    g_glUniformMatrix4fv = reinterpret_cast<PFN_glUniformMatrix4fv>(raw_resolve(self, "glUniformMatrix4fv"));
    g_glMapBufferRange = reinterpret_cast<PFN_glMapBufferRange>(raw_resolve(self, "glMapBufferRange"));
    g_glUnmapBuffer = reinterpret_cast<PFN_glUnmapBuffer>(raw_resolve(self, "glUnmapBuffer"));
    g_cached_prog = -1;
}

static void *resolve_shimmed(GLContext *self, const char *name) {
    if (strcmp(name, "glClearDepth") == 0) return reinterpret_cast<void *>(&shim_glClearDepth);
    if (strcmp(name, "glDepthRange") == 0) return reinterpret_cast<void *>(&shim_glDepthRange);
    if (strcmp(name, "glTexImage2D") == 0) return reinterpret_cast<void *>(&shim_glTexImage2D);
    if (strcmp(name, "glTexParameteri") == 0) return reinterpret_cast<void *>(&shim_glTexParameteri);
    if (strcmp(name, "glTexParameteriv") == 0) return reinterpret_cast<void *>(&shim_glTexParameteriv);
    if (strcmp(name, "glDrawBuffer") == 0) return reinterpret_cast<void *>(&shim_glDrawBuffer);
    if (strcmp(name, "glEnable") == 0) return reinterpret_cast<void *>(&shim_glEnable);
    if (strcmp(name, "glDisable") == 0) return reinterpret_cast<void *>(&shim_glDisable);
    if (strcmp(name, "glUseProgram") == 0) return reinterpret_cast<void *>(&shim_glUseProgram);
    if (strcmp(name, "glGetBufferSubData") == 0) return reinterpret_cast<void *>(&shim_glGetBufferSubData);
    if (strcmp(name, "glGetTexImage") == 0) return nullptr;

    void *proc = raw_resolve(self, name);
    if (proc) return proc;

    if (strcmp(name, "glPolygonMode") == 0) return reinterpret_cast<void *>(&stub_glPolygonMode);
    if (strcmp(name, "glPointSize") == 0) return reinterpret_cast<void *>(&stub_glPointSize);
    if (strcmp(name, "glLogicOp") == 0) return reinterpret_cast<void *>(&stub_glLogicOp);
    if (strcmp(name, "glClampColor") == 0) return reinterpret_cast<void *>(&stub_glClampColor);
    if (strcmp(name, "glPrimitiveRestartIndex") == 0) return reinterpret_cast<void *>(&stub_glPrimitiveRestartIndex);
    if (strcmp(name, "glProvokingVertex") == 0) return reinterpret_cast<void *>(&stub_glProvokingVertex);
    if (strcmp(name, "glBindFragDataLocation") == 0) return reinterpret_cast<void *>(&stub_glBindFragDataLocation);

    if (strcmp(name, "glProgramUniform1i") == 0) return reinterpret_cast<void *>(&fb_glProgramUniform1i);
    if (strcmp(name, "glProgramUniform1iv") == 0) return reinterpret_cast<void *>(&fb_glProgramUniform1iv);
    if (strcmp(name, "glProgramUniform2iv") == 0) return reinterpret_cast<void *>(&fb_glProgramUniform2iv);
    if (strcmp(name, "glProgramUniform3iv") == 0) return reinterpret_cast<void *>(&fb_glProgramUniform3iv);
    if (strcmp(name, "glProgramUniform4iv") == 0) return reinterpret_cast<void *>(&fb_glProgramUniform4iv);
    if (strcmp(name, "glProgramUniform1ui") == 0) return reinterpret_cast<void *>(&fb_glProgramUniform1ui);
    if (strcmp(name, "glProgramUniform1uiv") == 0) return reinterpret_cast<void *>(&fb_glProgramUniform1uiv);
    if (strcmp(name, "glProgramUniform2uiv") == 0) return reinterpret_cast<void *>(&fb_glProgramUniform2uiv);
    if (strcmp(name, "glProgramUniform3uiv") == 0) return reinterpret_cast<void *>(&fb_glProgramUniform3uiv);
    if (strcmp(name, "glProgramUniform4uiv") == 0) return reinterpret_cast<void *>(&fb_glProgramUniform4uiv);
    if (strcmp(name, "glProgramUniform1f") == 0) return reinterpret_cast<void *>(&fb_glProgramUniform1f);
    if (strcmp(name, "glProgramUniform1fv") == 0) return reinterpret_cast<void *>(&fb_glProgramUniform1fv);
    if (strcmp(name, "glProgramUniform2fv") == 0) return reinterpret_cast<void *>(&fb_glProgramUniform2fv);
    if (strcmp(name, "glProgramUniform3fv") == 0) return reinterpret_cast<void *>(&fb_glProgramUniform3fv);
    if (strcmp(name, "glProgramUniform4fv") == 0) return reinterpret_cast<void *>(&fb_glProgramUniform4fv);
    if (strcmp(name, "glProgramUniformMatrix2fv") == 0) return reinterpret_cast<void *>(&fb_glProgramUniformMatrix2fv);
    if (strcmp(name, "glProgramUniformMatrix3fv") == 0) return reinterpret_cast<void *>(&fb_glProgramUniformMatrix3fv);
    if (strcmp(name, "glProgramUniformMatrix4fv") == 0) return reinterpret_cast<void *>(&fb_glProgramUniformMatrix4fv);

    return nullptr;
}

static void ctx_enter_impl(GLContext *self) {
    if (!self->standalone || self->ctx == EGL_NO_CONTEXT || !self->m_eglMakeCurrent) return;
    EGLContext cur = self->m_eglGetCurrentContext ? self->m_eglGetCurrentContext() : EGL_NO_CONTEXT;
    if (cur != self->ctx) {
        self->prev_dpy = self->m_eglGetCurrentDisplay ? self->m_eglGetCurrentDisplay() : EGL_NO_DISPLAY;
        self->prev_draw = self->m_eglGetCurrentSurface ? self->m_eglGetCurrentSurface(EGL_DRAW) : EGL_NO_SURFACE;
        self->prev_read = self->m_eglGetCurrentSurface ? self->m_eglGetCurrentSurface(EGL_READ) : EGL_NO_SURFACE;
        self->prev_ctx = cur;
        self->has_prev = (cur != EGL_NO_CONTEXT && self->prev_dpy != EGL_NO_DISPLAY) ? 1 : 0;
        self->m_eglMakeCurrent(self->dpy, self->surf, self->surf, self->ctx);
        g_cached_prog = -1;
    }
}

static void ctx_exit_impl(GLContext *self) {
    if (!self->standalone || self->ctx == EGL_NO_CONTEXT || !self->m_eglMakeCurrent) return;
    EGLContext cur = self->m_eglGetCurrentContext ? self->m_eglGetCurrentContext() : EGL_NO_CONTEXT;
    if (cur == self->ctx) {
        g_cached_prog = -1;
        if (self->has_prev && self->prev_dpy != EGL_NO_DISPLAY) {
            self->m_eglMakeCurrent(self->prev_dpy, self->prev_draw, self->prev_read, self->prev_ctx);
        } else {
            self->m_eglMakeCurrent(self->dpy, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
        }
    }
}

static void ctx_release_impl(GLContext *self) {
    ctx_exit_impl(self);
    if (self->standalone && self->dpy != EGL_NO_DISPLAY) {
        if (self->ctx != EGL_NO_CONTEXT && self->m_eglDestroyContext) {
            self->m_eglDestroyContext(self->dpy, self->ctx);
        }
        if (self->surf != EGL_NO_SURFACE && self->m_eglDestroySurface) {
            self->m_eglDestroySurface(self->dpy, self->surf);
        }
        // Never call eglTerminate on Android's shared EGL_DEFAULT_DISPLAY: SDL2 owns it.
    }
    self->ctx = EGL_NO_CONTEXT;
    self->surf = EGL_NO_SURFACE;
}

static PyObject *GLContext_meth_load(GLContext *self, PyObject *arg) {
    const char *method = PyUnicode_AsUTF8(arg);
    if (!method) return nullptr;
    void *proc = resolve_shimmed(self, method);
    return PyLong_FromVoidPtr(proc);
}

static PyObject *GLContext_meth_enter(GLContext *self, PyObject *) {
    ctx_enter_impl(self);
    Py_RETURN_NONE;
}

static PyObject *GLContext_meth_exit_noargs(GLContext *self, PyObject *) {
    ctx_exit_impl(self);
    Py_RETURN_NONE;
}

static PyObject *GLContext_meth_exit_ctx(GLContext *self, PyObject *) {
    ctx_exit_impl(self);
    Py_RETURN_NONE;
}

static PyObject *GLContext_meth_release(GLContext *self, PyObject *) {
    ctx_release_impl(self);
    Py_RETURN_NONE;
}

static void GLContext_dealloc(GLContext *self) {
    ctx_release_impl(self);
    Py_TYPE(self)->tp_free(self);
}

static PyObject *meth_create_context(PyObject *, PyObject *args, PyObject *kwargs) {
    const char *mode = "standalone";
    const char *libgl = nullptr;
    const char *libegl = "libEGL.so";
    int glversion = 300;
    int device_index = 0;

    if (kwargs && PyDict_Check(kwargs)) {
        PyObject *v;
        if ((v = PyDict_GetItemString(kwargs, "mode")) && PyUnicode_Check(v)) {
            mode = PyUnicode_AsUTF8(v);
        }
        if ((v = PyDict_GetItemString(kwargs, "libgl")) && PyUnicode_Check(v)) {
            libgl = PyUnicode_AsUTF8(v);
        }
        if ((v = PyDict_GetItemString(kwargs, "libegl")) && PyUnicode_Check(v)) {
            libegl = PyUnicode_AsUTF8(v);
        }
        if ((v = PyDict_GetItemString(kwargs, "glversion")) && PyLong_Check(v)) {
            glversion = static_cast<int>(PyLong_AsLong(v));
        }
        if ((v = PyDict_GetItemString(kwargs, "device_index")) && PyLong_Check(v)) {
            device_index = static_cast<int>(PyLong_AsLong(v));
        }
    }
    (void)args;
    (void)glversion;
    (void)device_index;

    void *h_egl = dlopen(libegl ? libegl : "libEGL.so", RTLD_LAZY | RTLD_LOCAL);
    if (!h_egl) {
        PyErr_Format(PyExc_RuntimeError, "Android EGL: cannot load libEGL.so (%s)", dlerror());
        return nullptr;
    }

    void *h_gl = nullptr;
    if (libgl && libgl[0] != '\0' && strcmp(libgl, "libGL.so") != 0 && strcmp(libgl, "libGL.so.1") != 0) {
        h_gl = dlopen(libgl, RTLD_LAZY | RTLD_LOCAL);
    }
    if (!h_gl) h_gl = dlopen("libGLESv3.so", RTLD_LAZY | RTLD_LOCAL);
    if (!h_gl) h_gl = dlopen("libGLESv2.so", RTLD_LAZY | RTLD_LOCAL);
    if (!h_gl) {
        PyErr_Format(PyExc_RuntimeError, "Android EGL: cannot load libGLESv3.so/libGLESv2.so (%s)", dlerror());
        return nullptr;
    }

    auto m_eglGetDisplay = reinterpret_cast<PFN_eglGetDisplay>(dlsym(h_egl, "eglGetDisplay"));
    auto m_eglInitialize = reinterpret_cast<PFN_eglInitialize>(dlsym(h_egl, "eglInitialize"));
    auto m_eglBindAPI = reinterpret_cast<PFN_eglBindAPI>(dlsym(h_egl, "eglBindAPI"));
    auto m_eglChooseConfig = reinterpret_cast<PFN_eglChooseConfig>(dlsym(h_egl, "eglChooseConfig"));
    auto m_eglCreatePbufferSurface = reinterpret_cast<PFN_eglCreatePbufferSurface>(dlsym(h_egl, "eglCreatePbufferSurface"));
    auto m_eglCreateContext = reinterpret_cast<PFN_eglCreateContext>(dlsym(h_egl, "eglCreateContext"));
    auto m_eglMakeCurrent = reinterpret_cast<PFN_eglMakeCurrent>(dlsym(h_egl, "eglMakeCurrent"));
    auto m_eglDestroyContext = reinterpret_cast<PFN_eglDestroyContext>(dlsym(h_egl, "eglDestroyContext"));
    auto m_eglDestroySurface = reinterpret_cast<PFN_eglDestroySurface>(dlsym(h_egl, "eglDestroySurface"));
    auto m_eglGetCurrentDisplay = reinterpret_cast<PFN_eglGetCurrentDisplay>(dlsym(h_egl, "eglGetCurrentDisplay"));
    auto m_eglGetCurrentSurface = reinterpret_cast<PFN_eglGetCurrentSurface>(dlsym(h_egl, "eglGetCurrentSurface"));
    auto m_eglGetCurrentContext = reinterpret_cast<PFN_eglGetCurrentContext>(dlsym(h_egl, "eglGetCurrentContext"));
    auto m_eglGetProcAddress = reinterpret_cast<PFN_eglGetProcAddress>(dlsym(h_egl, "eglGetProcAddress"));

    if (!m_eglGetDisplay || !m_eglInitialize || !m_eglChooseConfig || !m_eglCreatePbufferSurface
        || !m_eglCreateContext || !m_eglMakeCurrent) {
        PyErr_SetString(PyExc_RuntimeError, "Android EGL: missing core EGL entry points");
        return nullptr;
    }

    GLContext *self = PyObject_New(GLContext, GLContext_type);
    if (!self) return nullptr;
    self->libegl = h_egl;
    self->libgl = h_gl;
    self->dpy = EGL_NO_DISPLAY;
    self->surf = EGL_NO_SURFACE;
    self->ctx = EGL_NO_CONTEXT;
    self->prev_dpy = EGL_NO_DISPLAY;
    self->prev_draw = EGL_NO_SURFACE;
    self->prev_read = EGL_NO_SURFACE;
    self->prev_ctx = EGL_NO_CONTEXT;
    self->has_prev = 0;
    self->standalone = (strcmp(mode, "detect") == 0) ? 0 : 1;
    self->m_eglGetProcAddress = m_eglGetProcAddress;
    self->m_eglMakeCurrent = m_eglMakeCurrent;
    self->m_eglDestroyContext = m_eglDestroyContext;
    self->m_eglDestroySurface = m_eglDestroySurface;
    self->m_eglGetCurrentDisplay = m_eglGetCurrentDisplay;
    self->m_eglGetCurrentSurface = m_eglGetCurrentSurface;
    self->m_eglGetCurrentContext = m_eglGetCurrentContext;

    if (self->standalone) {
        EGLDisplay dpy = m_eglGetDisplay(EGL_DEFAULT_DISPLAY);
        if (dpy == EGL_NO_DISPLAY) {
            Py_DECREF(self);
            PyErr_SetString(PyExc_RuntimeError, "Android EGL: eglGetDisplay(EGL_DEFAULT_DISPLAY) failed");
            return nullptr;
        }
        EGLint major = 0, minor = 0;
        if (!m_eglInitialize(dpy, &major, &minor)) {
            Py_DECREF(self);
            PyErr_SetString(PyExc_RuntimeError, "Android EGL: eglInitialize failed");
            return nullptr;
        }
        if (m_eglBindAPI) {
            m_eglBindAPI(EGL_OPENGL_ES_API);
        }

        EGLConfig cfg = nullptr;
        EGLint num_cfg = 0;
        const EGLint cfg_es3[] = {
            EGL_SURFACE_TYPE, EGL_PBUFFER_BIT,
            EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT,
            EGL_RED_SIZE, 8,
            EGL_GREEN_SIZE, 8,
            EGL_BLUE_SIZE, 8,
            EGL_ALPHA_SIZE, 8,
            EGL_NONE,
        };
        const EGLint cfg_es2[] = {
            EGL_SURFACE_TYPE, EGL_PBUFFER_BIT,
            EGL_RENDERABLE_TYPE, EGL_OPENGL_ES2_BIT,
            EGL_RED_SIZE, 8,
            EGL_GREEN_SIZE, 8,
            EGL_BLUE_SIZE, 8,
            EGL_ALPHA_SIZE, 8,
            EGL_NONE,
        };
        if (!m_eglChooseConfig(dpy, cfg_es3, &cfg, 1, &num_cfg) || num_cfg < 1) {
            if (!m_eglChooseConfig(dpy, cfg_es2, &cfg, 1, &num_cfg) || num_cfg < 1) {
                Py_DECREF(self);
                PyErr_SetString(PyExc_RuntimeError, "Android EGL: eglChooseConfig failed for GLES3 pbuffer");
                return nullptr;
            }
        }

        const EGLint pb_attribs[] = {EGL_WIDTH, 1, EGL_HEIGHT, 1, EGL_NONE};
        EGLSurface surf = m_eglCreatePbufferSurface(dpy, cfg, pb_attribs);
        if (surf == EGL_NO_SURFACE) {
            Py_DECREF(self);
            PyErr_SetString(PyExc_RuntimeError, "Android EGL: eglCreatePbufferSurface failed");
            return nullptr;
        }

        const EGLint ctx_attribs[] = {EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE};
        EGLContext ctx = m_eglCreateContext(dpy, cfg, EGL_NO_CONTEXT, ctx_attribs);
        if (ctx == EGL_NO_CONTEXT) {
            m_eglDestroySurface(dpy, surf);
            Py_DECREF(self);
            PyErr_SetString(PyExc_RuntimeError, "Android EGL: eglCreateContext(GLES 3.0) failed");
            return nullptr;
        }

        self->dpy = dpy;
        self->surf = surf;
        self->ctx = ctx;

        // Preserve SDL2's existing EGL context before binding our GLES3 context.
        self->prev_dpy = m_eglGetCurrentDisplay ? m_eglGetCurrentDisplay() : EGL_NO_DISPLAY;
        self->prev_draw = m_eglGetCurrentSurface ? m_eglGetCurrentSurface(EGL_DRAW) : EGL_NO_SURFACE;
        self->prev_read = m_eglGetCurrentSurface ? m_eglGetCurrentSurface(EGL_READ) : EGL_NO_SURFACE;
        self->prev_ctx = m_eglGetCurrentContext ? m_eglGetCurrentContext() : EGL_NO_CONTEXT;
        self->has_prev = (self->prev_ctx != EGL_NO_CONTEXT && self->prev_dpy != EGL_NO_DISPLAY) ? 1 : 0;

        if (!m_eglMakeCurrent(dpy, surf, surf, ctx)) {
            m_eglDestroyContext(dpy, ctx);
            m_eglDestroySurface(dpy, surf);
            self->ctx = EGL_NO_CONTEXT;
            self->surf = EGL_NO_SURFACE;
            Py_DECREF(self);
            PyErr_SetString(PyExc_RuntimeError, "Android EGL: eglMakeCurrent failed");
            return nullptr;
        }
    }

    init_shim_targets(self);
    return reinterpret_cast<PyObject *>(self);
}

static PyMethodDef GLContext_methods[] = {
    {"load", reinterpret_cast<PyCFunction>(GLContext_meth_load), METH_O, nullptr},
    {"load_opengl_function", reinterpret_cast<PyCFunction>(GLContext_meth_load), METH_O, nullptr},
    {"enter", reinterpret_cast<PyCFunction>(GLContext_meth_enter), METH_NOARGS, nullptr},
    {"exit", reinterpret_cast<PyCFunction>(GLContext_meth_exit_noargs), METH_NOARGS, nullptr},
    {"release", reinterpret_cast<PyCFunction>(GLContext_meth_release), METH_NOARGS, nullptr},
    {"__enter__", reinterpret_cast<PyCFunction>(GLContext_meth_enter), METH_NOARGS, nullptr},
    {"__exit__", reinterpret_cast<PyCFunction>(GLContext_meth_exit_ctx), METH_VARARGS, nullptr},
    {nullptr, nullptr, 0, nullptr},
};

static PyMemberDef GLContext_members[] = {
    {"standalone", T_BOOL, offsetof(GLContext, standalone), READONLY, nullptr},
    {nullptr, 0, 0, 0, nullptr},
};

static PyType_Slot GLContext_slots[] = {
    {Py_tp_methods, GLContext_methods},
    {Py_tp_members, GLContext_members},
    {Py_tp_dealloc, reinterpret_cast<void *>(GLContext_dealloc)},
    {0, nullptr},
};

static PyType_Spec GLContext_spec = {
    "glcontext.egl.GLContext",
    sizeof(GLContext),
    0,
    Py_TPFLAGS_DEFAULT,
    GLContext_slots,
};

static PyMethodDef module_methods[] = {
    {"create_context", reinterpret_cast<PyCFunction>(meth_create_context), METH_VARARGS | METH_KEYWORDS, nullptr},
    {nullptr, nullptr, 0, nullptr},
};

static PyModuleDef module_def = {
    PyModuleDef_HEAD_INIT,
    "egl",
    "Android EGL + OpenGL ES 3.0 backend for ModernGL",
    -1,
    module_methods,
};

extern "C" PyObject *PyInit_egl(void) {
    PyObject *module = PyModule_Create(&module_def);
    if (!module) return nullptr;
    GLContext_type = reinterpret_cast<PyTypeObject *>(PyType_FromSpec(&GLContext_spec));
    if (!GLContext_type) {
        Py_DECREF(module);
        return nullptr;
    }
    PyModule_AddObject(module, "GLContext", reinterpret_cast<PyObject *>(GLContext_type));
    return module;
}
