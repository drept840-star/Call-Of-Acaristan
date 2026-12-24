"""GPU sky pass and sprite/line batching for GLRenderer (Phase 1).

Renders horizon-locked night/dawn skies, procedural additive halos/shafts,
blob shadows, cached pygame Surface sprites, and anti-aliased line quads
directly inside the active HDR FBO, eliminating CPU sky repaints, sky uploads,
and GPU->CPU depth readbacks on frames without custom Python callbacks.
"""
from collections import OrderedDict
import math
import random

import numpy as np
import pygame

__all__ = ["SkyPass", "SpriteBatch", "ParticlePass", "DecalPass"]

_PDEPTH_UNIT = 5
_SURF_UNIT = 16           # first of _SURF_TEX texture slots, above every other pass's
_SURF_TEX = 12            # surface sprites drawn together may use this many textures

_SKY_VERT = """#version 330
in vec2 in_pos;
void main() {
    gl_Position = vec4(in_pos, 0.0, 1.0);
}
"""

_SKY_FRAG = """#version 330
uniform vec2 u_res;
uniform float u_hy, u_yaw, u_px_deg, u_t;
uniform vec3 u_top, u_bot, u_fog;
uniform vec3 u_right, u_up, u_fwd;
uniform float u_tan_h, u_tan_v;
uniform vec4 u_sodium, u_mist, u_moon;
uniform int u_clouds;
uniform bool u_upgrade;
layout(location = 0) out vec4 f_color;
layout(location = 1) out vec4 f_aux;
layout(location = 2) out float f_pdepth;

float ellipse_k(vec2 p, vec2 c, vec2 rad) {
    vec2 d = (p - c) / max(rad, vec2(1.0));
    float r = length(d);
    if (r >= 1.0) return 0.0;
    float f = 1.0 - r;
    return pow(f, 2.0) + 0.04 * f;
}

float _shash(vec2 p) {
    vec3 p3 = fract(p.xyx * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float _snoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = _shash(i);
    float b = _shash(i + vec2(1.0, 0.0));
    float c = _shash(i + vec2(0.0, 1.0));
    float d = _shash(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float _sfbm(vec2 p) {
    float v = 0.0;
    float a = 0.54;
    for (int i = 0; i < 4; i++) {
        v += a * _snoise(p);
        p = mat2(1.62, 1.18, -1.18, 1.62) * p + vec2(13.7, 7.1);
        a *= 0.48;
    }
    return v;
}

void main() {
    float y_py = u_res.y - gl_FragCoord.y;
    float hy = clamp(u_hy, -u_res.y, u_res.y * 2.0);
    float y_area = clamp(floor(u_res.y * 1.8) - hy, 0.0, 2.0 * u_res.y);
    float f = clamp((y_area + y_py - u_res.y * 0.2) / max(1.0, u_res.y * 1.6), 0.0, 1.0);
    vec3 col = mix(u_top, u_bot, pow(f, 0.8));
    vec2 p = vec2(gl_FragCoord.x, y_py);

    vec2 ndc = (gl_FragCoord.xy / max(u_res, vec2(1.0))) * 2.0 - 1.0;
    vec3 ray = normalize(u_fwd + u_right * (ndc.x * u_tan_h) + u_up * (ndc.y * u_tan_v));

    float moon_align = 0.0;
    if (u_moon.z > 0.5 && hy > 10.0) {
        float daz = mod(u_moon.x - u_yaw + 180.0, 360.0) - 180.0;
        vec2 mp = vec2(u_res.x * 0.5 + daz * u_px_deg, hy - u_moon.y * u_px_deg);
        float hrad = max(12.0, u_px_deg * 4.0);
        float mr = length(p - mp);
        moon_align = clamp(1.0 - mr / max(40.0, u_px_deg * 16.0), 0.0, 1.0);
        if (u_upgrade) {
            col += vec3(0.18, 0.22, 0.30) * exp(-mr / max(10.0, u_px_deg * 3.8)) * 0.65;
            col += vec3(0.32, 0.36, 0.44) * ellipse_k(p, mp, vec2(hrad * 0.65));
        } else {
            col += vec3(0.235, 0.259, 0.314) * ellipse_k(p, mp, vec2(hrad));
        }
        float r_disc = max(2.0, u_px_deg * 0.55);
        if (mr <= r_disc) {
            if (u_upgrade) {
                vec2 muv = (p - mp) / max(1.0, r_disc);
                float crat = 0.88 + 0.12 * _snoise(muv * 3.8 + vec2(4.1, 2.3));
                float limb = smoothstep(1.0, 0.65, mr / max(1.0, r_disc));
                col = mix(col, vec3(0.88, 0.91, 0.95) * crat, limb);
            } else {
                col = vec3(0.839, 0.863, 0.886);
            }
        }
    }

    if (u_upgrade && u_clouds > 0 && ray.y > -0.02) {
        // Perspective-projected 2-layer procedural fBM storm clouds
        float elev = max(0.055, ray.y);
        vec2 cuv = ray.xz / (elev + 0.16);
        float ts = u_t * 0.000018;
        float d1 = _sfbm(cuv * 0.58 + vec2(ts * 1.4, ts * 0.7));
        float d2 = _sfbm(cuv * 1.25 - vec2(ts * 2.1, -ts * 0.9) + vec2(d1 * 0.6, -d1 * 0.4));
        float cov = clamp(0.30 + float(u_clouds) * 0.085, 0.35, 0.82);
        float dens = smoothstep(1.0 - cov, 1.0 - cov + 0.42, d1 * 0.62 + d2 * 0.38);
        float hor_fade = smoothstep(-0.01, 0.22, ray.y);
        dens *= hor_fade;
        vec3 c_dark = mix(u_top * 0.45, vec3(0.022, 0.028, 0.044), 0.72);
        vec3 c_lit = mix(u_bot * 0.78, vec3(0.14, 0.17, 0.24), 0.45);
        float rim = smoothstep(0.15, 0.65, d2) * (1.0 - dens * 0.55);
        vec3 cloud_c = mix(c_dark, c_lit, rim * 0.65);
        // Silver-lining forward scatter around moon
        if (u_moon.z > 0.5) {
            cloud_c += vec3(0.32, 0.38, 0.50) * pow(moon_align, 2.2) * (0.25 + 0.75 * rim);
        }
        // Sodium city glow warming cloud undersides near the horizon
        if (u_sodium.w > 0.5) {
            float low_w = pow(clamp(1.0 - ray.y * 2.8, 0.0, 1.0), 1.8);
            cloud_c += u_sodium.rgb * (0.48 * low_w * (0.35 + 0.65 * (1.0 - d1)));
        }
        col = mix(col, cloud_c, dens * 0.84);
    } else {
        for (int i = 0; i < 8; i++) {
            if (i >= u_clouds) break;
            float fi = float(i);
            float cw = u_res.x * (0.45 + 0.12 * fi);
            float ch = max(6.0, u_res.y * (0.05 + 0.02 * fi));
            float drift = u_t * 0.004 * (1.0 + 0.4 * fi);
            float span = u_res.x + cw;
            float x = mod(fi * u_res.x * 0.37 + drift - u_yaw * u_px_deg * (0.9 + 0.05 * fi), span) - cw;
            float y = hy - u_res.y * (0.12 + 0.11 * fi);
            vec2 c = vec2(x + cw * 0.5, y + ch * 0.5);
            vec2 d = (p - c) / max(vec2(cw * 0.5, ch * 0.5), vec2(1.0));
            float rr = length(d);
            if (rr < 1.0) {
                float a = (rr < 0.4 ? 0.35 : (rr < 0.65 ? 0.28 : (rr < 0.85 ? 0.18 : 0.10)));
                col = mix(col, vec3(0.024, 0.031, 0.047), a);
            }
        }
    }

    if (u_sodium.w > 0.5 && hy > -u_res.y && hy < u_res.y * 2.0) {
        col += u_sodium.rgb * ellipse_k(p, vec2(u_res.x * 0.5, hy), vec2(u_res.x * 0.7, max(8.0, u_res.y * 0.2)));
    }
    if (u_mist.w > 0.5 && hy > -20.0 && hy < u_res.y + 20.0) {
        col += u_mist.rgb * ellipse_k(p, vec2(u_res.x * 0.5, hy), vec2(u_res.x * 0.9, max(4.0, u_res.y * 0.05)));
    }
    if (u_upgrade) {
        // Seamless horizon haze into scene fog so distant geometry merges smoothly
        float h_blend = smoothstep(0.14, -0.02, ray.y) * 0.65;
        col = mix(col, u_fog, h_blend);
    }

    f_color = vec4(col, 1.0);
    f_aux = vec4(0.5, 0.5, 1.0, 0.0);
    f_pdepth = 1000.0;
}
"""

_SKY_FRAG_MOBILE = """#version 330
uniform highp vec2 u_res;
uniform highp float u_hy, u_yaw, u_px_deg, u_t;
uniform vec3 u_top, u_bot, u_fog;
uniform vec4 u_sodium, u_mist, u_moon;
uniform int u_clouds;
layout(location = 0) out vec4 f_color;
layout(location = 1) out highp float f_pdepth;

float ellipse_k(vec2 p, vec2 c, vec2 rad) {
    vec2 d = (p - c) / max(rad, vec2(1.0));
    float r = length(d);
    if (r >= 1.0) return 0.0;
    float f = 1.0 - r;
    return f * f + 0.04 * f;
}

void main() {
    float y_py = u_res.y - gl_FragCoord.y;
    float hy = clamp(u_hy, -u_res.y, u_res.y * 2.0);
    float y_area = clamp(floor(u_res.y * 1.8) - hy, 0.0, 2.0 * u_res.y);
    float f = clamp((y_area + y_py - u_res.y * 0.2) / max(1.0, u_res.y * 1.6), 0.0, 1.0);
    vec3 col = mix(u_top, u_bot, pow(f, 0.8));
    vec2 p = vec2(gl_FragCoord.x, y_py);

    if (u_moon.z > 0.5 && hy > 10.0) {
        float daz = mod(u_moon.x - u_yaw + 180.0, 360.0) - 180.0;
        vec2 mp = vec2(u_res.x * 0.5 + daz * u_px_deg, hy - u_moon.y * u_px_deg);
        float hrad = max(12.0, u_px_deg * 4.0);
        col += vec3(0.235, 0.259, 0.314) * ellipse_k(p, mp, vec2(hrad));
        float r_disc = max(2.0, u_px_deg * 0.55);
        if (length(p - mp) <= r_disc) {
            col = vec3(0.839, 0.863, 0.886);
        }
    }

    int cn = min(4, u_clouds);
    for (int i = 0; i < 4; i++) {
        if (i >= cn) break;
        float fi = float(i);
        float cw = u_res.x * (0.48 + 0.14 * fi);
        float ch = max(6.0, u_res.y * (0.06 + 0.02 * fi));
        float drift = u_t * 0.004 * (1.0 + 0.4 * fi);
        float span = u_res.x + cw;
        float x = mod(fi * u_res.x * 0.37 + drift - u_yaw * u_px_deg * (0.9 + 0.05 * fi), span) - cw;
        float y = hy - u_res.y * (0.12 + 0.12 * fi);
        vec2 c = vec2(x + cw * 0.5, y + ch * 0.5);
        vec2 d = (p - c) / max(vec2(cw * 0.5, ch * 0.5), vec2(1.0));
        float rr = dot(d, d);
        if (rr < 1.0) {
            col = mix(col, vec3(0.024, 0.031, 0.047), (1.0 - rr) * 0.32);
        }
    }

    if (u_sodium.w > 0.5 && hy > -u_res.y && hy < u_res.y * 2.0) {
        col += u_sodium.rgb * ellipse_k(p, vec2(u_res.x * 0.5, hy), vec2(u_res.x * 0.7, max(8.0, u_res.y * 0.2)));
    }
    if (u_mist.w > 0.5 && hy > -20.0 && hy < u_res.y + 20.0) {
        col += u_mist.rgb * ellipse_k(p, vec2(u_res.x * 0.5, hy), vec2(u_res.x * 0.9, max(4.0, u_res.y * 0.05)));
    }

    f_color = vec4(col, 1.0);
    f_pdepth = 1000.0;
}
"""

_STAR_VERT = """#version 330
in vec2 in_pos;
in float in_b;
uniform vec2 u_res;
out float v_b;
void main() {
    float nx = (in_pos.x / u_res.x) * 2.0 - 1.0;
    float ny = 1.0 - (in_pos.y / u_res.y) * 2.0;
    gl_Position = vec4(nx, ny, 0.0, 1.0);
    gl_PointSize = 1.0;
    v_b = in_b;
}
"""

_STAR_FRAG = """#version 330
in float v_b;
out vec4 f_color;
void main() {
    f_color = vec4(v_b, v_b, min(1.0, v_b * 1.12), 1.0);
}
"""

_LINE_VERT = """#version 330
in vec2 in_pos;
in vec4 in_col;
in float in_depth;
out vec4 v_col;
void main() {
    gl_Position = vec4(in_pos, in_depth * 2.0 - 1.0, 1.0);
    v_col = in_col;
}
"""

_LINE_FRAG = """#version 330
in vec4 v_col;
out vec4 f_color;
void main() {
    f_color = v_col;
}
"""

# Quad sprite shader: kind 0 = halo, 1 = shaft, 2 = blob
_SPRITE_VERT = """#version 330
in vec2 in_corner;          // -1..1
in vec4 in_rect;            // sx, sy, rx, ry (px, top-left origin)
in vec4 in_col;             // rgb (0..1) + hdr
in vec4 in_core;            // rgb (0..1) + core_boost
in vec4 in_params;          // power, peak, core_r, rim
in vec4 in_occ;             // depth_enc, occ_limit_m, flags (light + 2*soft + 4*kind), hard_blob
uniform vec2 u_res;
uniform vec2 u_uv_scale;
uniform sampler2D u_pdepth;
out vec2 v_q;
out vec2 v_uv;
flat out vec4 v_col;
flat out vec4 v_core;
flat out vec4 v_params;
flat out vec4 v_occ;
flat out float v_vis;

void main() {
    vec2 px = in_rect.xy + in_corner * in_rect.zw;
    vec2 ndc = vec2((px.x / u_res.x) * 2.0 - 1.0, 1.0 - (px.y / u_res.y) * 2.0);
    int flags = int(in_occ.z + 0.5);
    bool is_light = (flags & 1) != 0;
    float vis = 1.0;
    if (is_light) {
        float seen = 0.0;
        float lit = 0.0;
        float lim = in_occ.y;
        for (int dy = -3; dy <= 3; dy += 3) {
            for (int dx = -3; dx <= 3; dx += 3) {
                vec2 ap = in_rect.xy + vec2(float(dx), float(dy));
                if (ap.x >= 0.0 && ap.x < u_res.x && ap.y >= 0.0 && ap.y < u_res.y) {
                    vec2 auv = vec2(ap.x / u_res.x, 1.0 - ap.y / u_res.y);
                    seen += 1.0;
                    if (texture(u_pdepth, auv * u_uv_scale).r >= lim) lit += 1.0;
                }
            }
        }
        vis = seen > 0.0 ? lit / seen : 1.0;
        if (vis >= 0.75) vis = 1.0;
    }
    gl_Position = vec4(ndc, in_occ.x * 2.0 - 1.0, 1.0);
    v_q = in_corner;
    v_uv = ndc * 0.5 + 0.5;
    v_col = in_col;
    v_core = in_core;
    v_params = in_params;
    v_occ = in_occ;
    v_vis = vis;
}
"""

_SPRITE_FRAG = """#version 330
in vec2 v_q;
in vec2 v_uv;
flat in vec4 v_col;
flat in vec4 v_core;
flat in vec4 v_params;
flat in vec4 v_occ;
flat in float v_vis;
uniform sampler2D u_pdepth;
uniform vec2 u_uv_scale;
out vec4 f_color;

const float BAYER[16] = float[16](0., 8., 2., 10., 12., 4., 14., 6., 3., 11., 1., 9., 15., 7., 13., 5.);

void main() {
    int flags = int(v_occ.z + 0.5);
    bool is_light = (flags & 1) != 0;
    bool is_soft = (flags & 2) != 0;
    int kind = (flags >> 2) & 3;
    if (is_light && v_vis <= 0.06) discard;
    if (is_light && !is_soft) {
        if (texture(u_pdepth, v_uv * u_uv_scale).r < v_occ.y) discard;
    }

    if (kind == 2) {
        // Blob shadow or hard blood disc
        float d = dot(v_q, v_q);
        if (d >= 1.0) discard;
        float a = v_occ.w > 0.5 ? 1.0 : pow(1.0 - d, 1.6) * v_params.y;
        f_color = vec4(v_col.rgb, a);
        return;
    }

    if (kind == 1) {
        // Tapered volumetric light shaft: v_q.y in [-1, 1] top -> bottom
        float ay = clamp(v_q.y * 0.5 + 0.5, 0.0, 1.0);
        float halfw = mix(v_params.z, 1.0, ay);
        float across = pow(clamp(1.0 - abs(v_q.x) / max(0.02, halfw), 0.0, 1.0), 1.5);
        float down = 1.0 - 0.45 * ay;
        float inten = v_params.y * across * down * v_vis;
        if (inten <= 0.002) discard;
        f_color = vec4(v_col.rgb * inten * v_col.a, 0.0);
        return;
    }

    // Kind 0: radial / squircle halo
    float power = max(0.5, v_params.x);
    float rr = pow(pow(abs(v_q.x), power) + pow(abs(v_q.y), power), 1.0 / power);
    if (rr >= 1.06) discard;
    float inten;
    if (v_params.w > 0.5) {
        float edge = clamp((1.06 - rr) / 0.22, 0.0, 1.0);
        float fill = pow(clamp(rr / 0.88, 0.0, 1.0), 2.0);
        inten = v_params.y * edge * (0.45 + 0.55 * fill);
    } else {
        float f = clamp(1.0 - rr, 0.0, 1.0);
        inten = v_params.y * (pow(f, power) + 0.04 * f * step(0.0, -v_core.a));
    }
    vec3 rgb = v_col.rgb * inten;
    if (v_core.a > 0.001 && rr < v_params.z) {
        float cf = pow(clamp(1.0 - rr / max(0.02, v_params.z), 0.0, 1.0), 1.5);
        rgb += v_core.rgb * (v_core.a * cf);
    }
    ivec2 bp = ivec2(gl_FragCoord.xy) & 3;
    float dither = (BAYER[bp.y * 4 + bp.x] / 16.0 - 0.5) * (0.7 / 255.0);
    rgb = max(vec3(0.0), rgb * v_col.a * v_vis + dither);
    f_color = vec4(rgb, 0.0);
}
"""

_SURF_VERT = """#version 330
in vec4 in_rect;    // x0, y0, x1, y1 in NDC (y0 = top)
in vec4 in_a;       // flip_x, depth, additive, gain
in vec3 in_b;       // phys_bot, phys_top, texture slot
out vec2 v_uv;
out vec2 v_scr_uv;
flat out vec4 v_a;
flat out vec3 v_b;
void main() {
    vec2 c = vec2(float(gl_VertexID & 1), float(gl_VertexID >> 1));
    vec2 pos = vec2(c.x < 0.5 ? in_rect.x : in_rect.z, c.y < 0.5 ? in_rect.y : in_rect.w);
    gl_Position = vec4(pos, in_a.y * 2.0 - 1.0, 1.0);
    v_uv = vec2(in_a.x > 0.5 ? 1.0 - c.x : c.x, 1.0 - c.y);
    v_scr_uv = pos * 0.5 + 0.5;
    v_a = in_a;
    v_b = in_b;
}
"""

# Output is premultiplied, so alpha and additive sprites share one blend mode and one draw.
_SURF_FRAG = """#version 330
in vec2 v_uv;
in vec2 v_scr_uv;
flat in vec4 v_a;
flat in vec3 v_b;
uniform sampler2D u_tex[%d];
uniform sampler2D u_pdepth;
uniform vec2 u_uv_scale;
out vec4 f_color;
vec4 pick(int i) {
    switch (i) {
%s
    }
    return vec4(0.0);
}
void main() {
    if (v_b.x > 0.0) {
        float lim = mix(v_b.x, v_b.y, v_uv.y);
        if (texture(u_pdepth, v_scr_uv * u_uv_scale).r < lim) discard;
    }
    vec4 c = pick(int(v_b.z + 0.5));
    if (v_a.z > 0.5) {
        vec3 rgb = min(vec3(1.5), c.rgb * c.a * v_a.w);
        if (dot(rgb, vec3(1.0)) <= 0.004) discard;
        f_color = vec4(rgb, 0.0);
    } else {
        c.a = clamp(c.a * v_a.w, 0.0, 1.0);
        if (c.a <= 0.01) discard;
        f_color = vec4(c.rgb * c.a, c.a);
    }
}
""" % (_SURF_TEX, "\n".join("        case %d: return textureLod(u_tex[%d], v_uv, 0.0);" % (i, i) for i in range(_SURF_TEX)))
_PART_VERT = """#version 330
in vec2 in_corner;
in vec3 in_pos;
in vec3 in_vel;
in vec4 in_col;
in vec4 in_meta;   // size_m, kind, u_age, seed
uniform vec3 u_cam, u_right, u_up, u_fwd;
uniform vec2 u_res;
uniform float u_focal, u_near, u_far;
out vec2 v_q;
out vec2 v_uv;
out float v_z;
flat out vec4 v_col;
flat out vec4 v_meta;
void main() {
    vec3 d = in_pos - u_cam;
    float x = dot(d, u_right), y = dot(d, u_up), z = dot(d, u_fwd);
    if (z <= u_near) {
        gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
        v_q = vec2(0.0); v_uv = vec2(0.0); v_z = -1.0; v_col = vec4(0.0); v_meta = vec4(0.0);
        return;
    }
    float sx = u_res.x * 0.5 + (x / z) * u_focal;
    float sy = u_res.y * 0.5 - (y / z) * u_focal;
    float px_r = max(1.0, in_meta.x * (u_focal / z));
    int kind = int(in_meta.y + 0.5);
    vec2 off;
    if (kind == 1 || kind == 4) {
        // Velocity-stretched streak for sparks and embers
        vec2 sv = vec2(dot(in_vel, u_right), -dot(in_vel, u_up)) * (u_focal / z) * 0.032;
        float sl = length(sv);
        vec2 dir = sl > 0.5 ? (sv / sl) : vec2(1.0, 0.0);
        vec2 perp = vec2(-dir.y, dir.x);
        float len = max(px_r, min(28.0, sl + px_r));
        off = dir * (in_corner.x * len) + perp * (in_corner.y * max(1.0, px_r * 0.55));
    } else if (kind == 2) {
        // Spinning brass casing
        float a = in_meta.w + in_meta.z * 20.0;
        float ca = cos(a), sa = sin(a);
        vec2 c = vec2(in_corner.x * 1.4, in_corner.y * 0.55) * max(1.4, px_r);
        off = vec2(c.x * ca - c.y * sa, c.x * sa + c.y * ca);
    } else {
        off = in_corner * px_r;
    }
    vec2 p = vec2(sx, sy) + off;
    vec2 ndc = vec2((p.x / u_res.x) * 2.0 - 1.0, 1.0 - (p.y / u_res.y) * 2.0);
    float slot = (kind == 1 || kind == 4) ? 6.0 : 3.0;
    float lin = clamp(z / u_far, 0.0, 1.0) * 0.999;
    float depth = ((7.0 - slot) + lin) / 8.0;
    gl_Position = vec4(ndc, depth * 2.0 - 1.0, 1.0);
    v_q = in_corner;
    v_uv = ndc * 0.5 + 0.5;
    v_z = z;
    v_col = in_col;
    v_meta = in_meta;
}
"""

_PART_FRAG = """#version 330
in vec2 v_q;
in vec2 v_uv;
in float v_z;
flat in vec4 v_col;
flat in vec4 v_meta;
uniform sampler2D u_pdepth;
uniform vec2 u_uv_scale;
uniform float u_hdr_scale;
uniform int u_mode; // 0 = alpha (smoke/dust/casing/debris), 1 = additive (spark/ember)
out vec4 f_color;
void main() {
    if (v_z <= 0.0) discard;
    int kind = int(v_meta.y + 0.5);
    bool is_add = (kind == 1 || kind == 4);
    if ((u_mode == 1) != is_add) discard;

    float sd = texture(u_pdepth, v_uv * u_uv_scale).r;
    if (sd < v_z - 0.08) discard;
    float soft = clamp((sd - v_z + 0.08) / max(0.12, v_meta.x * 1.4), 0.0, 1.0);

    float d2 = dot(v_q, v_q);
    if (kind == 2 || kind == 5) {
        if (max(abs(v_q.x), abs(v_q.y)) > 1.0) discard;
        float shade = 0.78 + 0.22 * (1.0 - v_q.y);
        f_color = vec4(v_col.rgb * shade, v_col.a * soft);
        return;
    }
    if (d2 >= 1.0) discard;
    if (is_add) {
        float core = exp(-d2 * 4.5);
        vec3 rgb = v_col.rgb * (core * v_col.a * u_hdr_scale * soft);
        f_color = vec4(rgb, 0.0);
    } else {
        float ang = atan(v_q.y, v_q.x);
        float lobe = 0.88 + 0.12 * sin(ang * 3.0 + v_meta.w);
        float f = clamp(1.0 - d2 / lobe, 0.0, 1.0);
        float a = pow(f, 1.65) * v_col.a * soft;
        if (a <= 0.005) discard;
        f_color = vec4(v_col.rgb, a);
    }
}
"""

_DECAL_VERT = """#version 330
in vec2 in_corner;
in vec3 in_pos;
in vec2 in_meta;   // radius_m, yaw_rad (ground yaw or wall surface normal yaw)
in vec4 in_col;
in vec2 in_extra;  // kind (+16 for vertical wall decal), wet
uniform vec3 u_cam, u_right, u_up, u_fwd;
uniform float u_focal, u_hw, u_hh, u_near, u_far;
out vec2 v_q;
out vec2 v_uv;
out float v_z;
flat out vec4 v_col;
flat out vec2 v_extra;
flat out float v_yaw;
void main() {
    bool is_wall = in_extra.x >= 15.5;
    float c = cos(in_meta.y), s = sin(in_meta.y);
    vec3 w;
    if (is_wall) {
        // Wall normal N = (sin(yaw), 0, cos(yaw)), tangent T = (cos(yaw), 0, -sin(yaw)), B = (0, 1, 0)
        vec3 n = vec3(s, 0.0, c);
        vec3 t = vec3(c, 0.0, -s);
        w = in_pos + n * 0.024 + t * (in_corner.x * in_meta.x) + vec3(0.0, in_corner.y * in_meta.x, 0.0);
    } else {
        vec2 rot = vec2(in_corner.x * c - in_corner.y * s,
                        in_corner.x * s + in_corner.y * c) * in_meta.x;
        w = in_pos + vec3(rot.x, 0.0, rot.y);
    }
    vec3 d = w - u_cam;
    float x = dot(d, u_right), y = dot(d, u_up), z = dot(d, u_fwd);
    v_z = z;
    v_q = in_corner;
    v_col = in_col;
    v_extra = vec2(is_wall ? (in_extra.x - 16.0) : in_extra.x, in_extra.y);
    v_yaw = in_meta.y;
    if (z <= u_near) {
        gl_Position = vec4(0.0, 0.0, -2.0, 1.0);
        v_uv = vec2(0.0);
        return;
    }
    vec4 clip = vec4(x * u_focal / u_hw, y * u_focal / u_hh,
                     (z * (u_far + u_near) - 2.0 * u_far * u_near) / (u_far - u_near), z);
    gl_Position = clip;
    v_uv = (clip.xy / clip.w) * 0.5 + 0.5;
}
"""

_DECAL_FRAG = """#version 330
in vec2 v_q;
in vec2 v_uv;
in float v_z;
flat in vec4 v_col;
flat in vec2 v_extra;
flat in float v_yaw;
uniform sampler2D u_pdepth;
uniform vec2 u_uv_scale;
out vec4 f_color;
void main() {
    if (v_z <= 0.05) discard;
    float sd = texture(u_pdepth, v_uv * u_uv_scale).r;
    if (sd >= 900.0 || abs(v_z - sd) > 0.30) discard;
    int kind = int(v_extra.x + 0.5);
    vec3 rgb = v_col.rgb;
    float a = 0.0;

    if (kind == 4) {
        // Directional bootprint (forefoot pad + heel pad along local Y)
        vec2 q = v_q;
        vec2 fore = (q - vec2(0.0, 0.30)) / vec2(0.46, 0.48);
        vec2 heel = (q - vec2(0.0, -0.46)) / vec2(0.38, 0.34);
        float d = min(length(fore), length(heel));
        if (d >= 1.05) discard;
        float rim = smoothstep(0.78, 0.96, d) * (1.0 - smoothstep(0.96, 1.06, d));
        float inside = smoothstep(1.0, 0.72, d);
        float tread = 0.88 + 0.12 * sin(q.y * 28.0);
        rgb = mix(v_col.rgb * tread, min(vec3(1.0), v_col.rgb * 1.45 + 0.08), rim * 0.65);
        a = v_col.a * max(inside * 0.72, rim * 0.45);
    } else if (kind == 5) {
        // Twin parallel vehicle tyre tread tracks along local Y
        float ax = abs(v_q.x);
        float band = smoothstep(0.42, 0.48, ax) * (1.0 - smoothstep(0.86, 0.94, ax));
        float len_fade = smoothstep(1.0, 0.72, abs(v_q.y));
        if (band * len_fade <= 0.02) discard;
        float chev = 0.72 + 0.28 * sin((v_q.y * 18.0 + ax * 8.0) * 1.6);
        rgb = v_col.rgb * chev;
        a = v_col.a * band * len_fade * (0.62 + 0.38 * chev);
    } else if (kind == 6) {
        // Bullet pockmark: dark deep core + bright chipped rim + tiny star cracks
        float ang = atan(v_q.y, v_q.x);
        float star = 0.82 + 0.18 * sin(ang * 5.0 + v_yaw * 3.7) * cos(ang * 3.0 - v_yaw * 2.1);
        float r = length(v_q) / star;
        if (r >= 1.0) discard;
        float hole = smoothstep(0.46, 0.24, r);
        float chip = smoothstep(0.28, 0.48, r) * (1.0 - smoothstep(0.62, 0.98, r));
        rgb = mix(min(vec3(1.0), v_col.rgb * 1.85 + 0.14), v_col.rgb * 0.22, hole);
        a = v_col.a * max(hole * 0.96, chip * 0.68);
    } else {
        float ang = atan(v_q.y, v_q.x);
        float wobble;
        if (kind == 0) {
            wobble = 0.78 + 0.11 * sin(ang * 3.0 + v_yaw * 2.7)
                   + 0.07 * cos(ang * 5.0 - v_yaw * 4.1)
                   + 0.04 * sin(ang * 7.0 + v_yaw * 1.9);
        } else {
            wobble = 0.84 + 0.16 * sin(ang * 4.0 + v_yaw * 3.0) * cos(ang * 3.0 - v_yaw);
        }
        float r = length(v_q) / wobble;
        if (r >= 1.0) discard;
        float edge = smoothstep(1.0, kind == 0 ? 0.88 : (kind == 2 ? 0.35 : 0.22), r);
        if (kind == 0) {
            rgb *= mix(0.68, 0.96, smoothstep(0.0, 0.65, r)) * mix(1.0, 0.72, smoothstep(0.75, 0.98, r));
        } else if (kind == 1) {
            // Scorch: dark carbon core with subtle radial soot rays
            float rays = 0.82 + 0.18 * sin(ang * 9.0 + v_yaw * 5.1);
            rgb *= mix(0.35, 1.0, smoothstep(0.15, 0.85, r)) * rays;
        } else if (kind == 2) {
            // Crater: deep center pit + light dusty blast ring
            float pit = smoothstep(0.55, 0.18, r);
            float rim = smoothstep(0.45, 0.68, r) * (1.0 - smoothstep(0.72, 1.0, r));
            rgb = mix(v_col.rgb, min(vec3(1.0), v_col.rgb * 1.7 + 0.08), rim * 0.55) * mix(1.0, 0.32, pit);
        }
        a = v_col.a * edge;
    }
    if (a <= 0.01) discard;
    f_color = vec4(rgb, a);
}
"""

_CORNERS = np.array(((-1.0, -1.0), (1.0, -1.0), (-1.0, 1.0),
                     (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)), dtype=np.float32)


class SkyPass:
    """Horizon-locked GPU night/dawn sky."""

    def __init__(self, ctx, mobile_fast=False):
        self.ctx = ctx
        self._mobile_fast = bool(mobile_fast)
        from .gles import compile_program as _compile_program
        if self._mobile_fast:
            self._prog = _compile_program(
                ctx, vertex_shader=_SKY_VERT, fragment_shader=_SKY_FRAG_MOBILE,
                mobile_mediump=True,
            )
        else:
            self._prog = _compile_program(ctx, vertex_shader=_SKY_VERT, fragment_shader=_SKY_FRAG)
        self._star_prog = _compile_program(ctx, vertex_shader=_STAR_VERT, fragment_shader=_STAR_FRAG)
        quad = np.array((-1.0, -1.0, 1.0, -1.0, -1.0, 1.0, 1.0, 1.0), dtype=np.float32)
        self._vbo = ctx.buffer(quad.tobytes())
        self._vao = ctx.vertex_array(self._prog, [(self._vbo, "2f", "in_pos")])
        self._star_vbo = ctx.buffer(reserve=4096, dynamic=True)
        self._star_vao = ctx.vertex_array(self._star_prog, [(self._star_vbo, "2f 1f", "in_pos", "in_b")])
        self._star_cache = {}

    def _stars(self, seed, count, star_cut):
        key = (int(seed), int(count), float(star_cut))
        pts = self._star_cache.get(key)
        if pts is None:
            rng = random.Random(int(seed) + 404)
            out = []
            for i in range(int(count)):
                az, el, tw = rng.uniform(-180, 180), rng.uniform(0.04, 1.0), rng.random()
                if rng.random() < star_cut:
                    continue
                out.append((i, az, el, tw))
            if len(self._star_cache) > 16:
                self._star_cache.clear()
            pts = self._star_cache[key] = tuple(out)
        return pts

    def render(self, r, mrt_fbo, color_fbo, spec):
        import moderngl
        ctx = self.ctx
        w, h = r.w, r.h
        hy = float(r.horizon_y())
        yaw = math.degrees(math.atan2(r.fwd[0], r.fwd[2]))
        px_deg = w / max(1.0, float(r.fov))
        top = spec["top"]
        bot = spec["bot"]
        sod = spec.get("sodium")
        mist = spec.get("mist")
        moon = spec.get("moon")
        t = float(spec.get("t", 0.0))

        mrt_fbo.use()
        ctx.viewport = (0, 0, w, h)
        ctx.color_mask = (True, True, True, True)
        ctx.disable(moderngl.DEPTH_TEST | moderngl.BLEND | moderngl.CULL_FACE)
        p = self._prog
        p["u_res"].value = (float(w), float(h))
        p["u_hy"].value = hy
        p["u_yaw"].value = yaw
        p["u_px_deg"].value = px_deg
        p["u_t"].value = t
        p["u_top"].value = (top[0] / 255.0, top[1] / 255.0, top[2] / 255.0)
        p["u_bot"].value = (bot[0] / 255.0, bot[1] / 255.0, bot[2] / 255.0)
        fog = getattr(r, "fog", bot)
        if "u_fog" in p:
            p["u_fog"].value = (fog[0] / 255.0, fog[1] / 255.0, fog[2] / 255.0)
        p["u_sodium"].value = ((sod[0] / 255.0, sod[1] / 255.0, sod[2] / 255.0, 1.0)
                               if sod is not None else (0.0, 0.0, 0.0, 0.0))
        p["u_mist"].value = ((mist[0] / 255.0, mist[1] / 255.0, mist[2] / 255.0, 1.0)
                             if mist is not None else (0.0, 0.0, 0.0, 0.0))
        p["u_moon"].value = ((float(moon[0]), float(moon[1]), 1.0, 0.0)
                             if moon else (0.0, 0.0, 0.0, 0.0))
        p["u_clouds"].value = min(4 if self._mobile_fast else 8, int(spec.get("clouds", 0)))
        if not self._mobile_fast:
            p["u_right"].value = tuple(float(x) for x in r.right)
            p["u_up"].value = tuple(float(x) for x in r.up)
            p["u_fwd"].value = tuple(float(x) for x in r.fwd)
            p["u_tan_h"].value = float(getattr(r, "tan_h", 0.7))
            p["u_tan_v"].value = float(getattr(r, "tan_v", 0.5))
            import os as _os
            try:
                from core.user_settings import SETTINGS as _S
                _q = int(_S.quality_3d)
            except Exception:
                _q = 2
            _up = (
                not getattr(r, "_mobile_fast", False)
                and _q >= 1
                and _os.environ.get("ACA_SHADER_UPGRADE", "1").strip().lower() not in ("0", "false", "off")
            )
            p["u_upgrade"].value = bool(_up)
        self._vao.render(moderngl.TRIANGLE_STRIP)

        stars = int(spec.get("stars", 0))
        star_cut = float(spec.get("star_cut", 0.0))
        if stars > 0 and star_cut < 1.0 and hy > 4.0:
            rows = []
            h_span = min(hy, float(h)) * 0.98
            for i, az, el, tw in self._stars(spec.get("seed", 0), stars, star_cut):
                sx = w * 0.5 + ((az - yaw + 180.0) % 360.0 - 180.0) * px_deg
                sy = hy - el * h_span
                if 0.0 <= sx < w and 0.0 <= sy < hy - 3.0:
                    b = ((60.0 + 120.0 * tw) * (0.55 + 0.45 * math.sin(t * 0.0017 + i))) / 255.0
                    rows.append((sx + 0.5, sy + 0.5, b))
            if rows:
                arr = np.asarray(rows, dtype=np.float32)
                if arr.nbytes > self._star_vbo.size:
                    self._star_vao.release()
                    self._star_vbo.release()
                    self._star_vbo = ctx.buffer(reserve=arr.nbytes * 2, dynamic=True)
                    self._star_vao = ctx.vertex_array(self._star_prog, [(self._star_vbo, "2f 1f", "in_pos", "in_b")])
                self._star_vbo.write(arr)
                color_fbo.use()
                ctx.viewport = (0, 0, w, h)
                self._star_prog["u_res"].value = (float(w), float(h))
                self._star_vao.render(moderngl.POINTS, vertices=len(rows))
        mrt_fbo.use()
        ctx.viewport = (0, 0, w, h)

    def release(self):
        for o in (self._vao, self._vbo, self._star_vao, self._star_vbo):
            try:
                o.release()
            except Exception:
                pass


class SpriteBatch:
    """GPU line-quad and procedural/surface sprite renderer."""

    def __init__(self, ctx):
        self.ctx = ctx
        from .gles import compile_program as _compile_program
        self._line_prog = _compile_program(ctx, vertex_shader=_LINE_VERT, fragment_shader=_LINE_FRAG)
        self._line_vbo = ctx.buffer(reserve=1 << 18, dynamic=True)
        self._line_vao = ctx.vertex_array(self._line_prog, [(self._line_vbo, "2f 4f 1f", "in_pos", "in_col", "in_depth")])

        self._spr_prog = _compile_program(ctx, vertex_shader=_SPRITE_VERT, fragment_shader=_SPRITE_FRAG)
        self._spr_vbo = ctx.buffer(reserve=1 << 19, dynamic=True)
        self._spr_vao = ctx.vertex_array(
            self._spr_prog,
            [(self._spr_vbo, "2f 4f 4f 4f 4f 4f", "in_corner", "in_rect", "in_col", "in_core", "in_params", "in_occ")],
        )

        self._surf_prog = _compile_program(ctx, vertex_shader=_SURF_VERT, fragment_shader=_SURF_FRAG)
        self._surf_prog["u_tex"].value = tuple(range(_SURF_UNIT, _SURF_UNIT + _SURF_TEX))
        self._surf_prog["u_pdepth"].value = _PDEPTH_UNIT
        self._surf_vbo = ctx.buffer(reserve=1 << 15, dynamic=True)
        self._surf_vao = self._surf_vertex_array()
        self._surf_rows, self._surf_slots = [], {}      # queued quads, texture key -> slot
        self._surf_cache = OrderedDict()

    def _surf_vertex_array(self):
        return self.ctx.vertex_array(
            self._surf_prog, [(self._surf_vbo, "4f 4f 3f/i", "in_rect", "in_a", "in_b")])

    @staticmethod
    def partition(items):
        """Split renderer items into (gpu_items, cpu_items)."""
        gpu, cpu = [], []
        for it in items:
            _k, kind, d = it
            if callable(kind):
                cpu.append(it)
            elif kind in ("line", "lines"):
                gpu.append(it)
            elif kind == "sprite":
                fn = d[0]
                if (getattr(fn, "_gl_spec", None) is not None
                        or getattr(fn, "_gl_surf", None) is not None
                        or getattr(fn, "_gl_lines", None) is not None):
                    gpu.append(it)
                else:
                    cpu.append(it)
            else:
                cpu.append(it)
        return gpu, cpu

    def _surf_tex(self, key, surf):
        ent = self._surf_cache.get(key)
        if ent is not None and ent[0] == surf.get_size():
            self._surf_cache.move_to_end(key)
            return ent[1]
        if ent is not None:
            try:
                ent[1].release()
            except Exception:
                pass
            del self._surf_cache[key]
        import moderngl
        w, h = surf.get_size()
        raw = pygame.image.tobytes(surf, "RGBA", True)
        tex = self.ctx.texture((w, h), 4, raw)
        tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        tex.repeat_x = tex.repeat_y = False
        if len(self._surf_cache) >= 512:
            _k, (_sz, old) = self._surf_cache.popitem(last=False)
            try:
                old.release()
            except Exception:
                pass
        self._surf_cache[key] = (surf.get_size(), tex)
        return tex

    def _emit_line_quads(self, w, h, segs, depth_enc):
        rows = []
        hw, hh = w * 0.5, h * 0.5
        for p0, p1, col, width in segs:
            x0, y0 = p0[0], p0[1]
            x1, y1 = p1[0], p1[1]
            dx, dy = x1 - x0, y1 - y0
            ln = math.hypot(dx, dy)
            if ln < 1e-4:
                nx, ny = 0.0, max(0.5, width * 0.5)
            else:
                rad = max(0.5, float(width) * 0.5)
                nx, ny = -dy / ln * rad, dx / ln * rad
            r_ = col[0] / 255.0
            g_ = col[1] / 255.0
            b_ = col[2] / 255.0
            a_ = (col[3] / 255.0) if len(col) > 3 else 1.0
            ax, ay = (x0 + nx) / hw - 1.0, 1.0 - (y0 + ny) / hh
            bx, by = (x0 - nx) / hw - 1.0, 1.0 - (y0 - ny) / hh
            cx, cy = (x1 + nx) / hw - 1.0, 1.0 - (y1 + ny) / hh
            dx2, dy2 = (x1 - nx) / hw - 1.0, 1.0 - (y1 - ny) / hh
            rows.extend((
                (ax, ay, r_, g_, b_, a_, depth_enc),
                (bx, by, r_, g_, b_, a_, depth_enc),
                (cx, cy, r_, g_, b_, a_, depth_enc),
                (bx, by, r_, g_, b_, a_, depth_enc),
                (dx2, dy2, r_, g_, b_, a_, depth_enc),
                (cx, cy, r_, g_, b_, a_, depth_enc),
            ))
        return rows

    def _draw_line_rows(self, rows, depth_test):
        if not rows:
            return
        import moderngl
        ctx = self.ctx
        arr = np.asarray(rows, dtype=np.float32)
        if arr.nbytes > self._line_vbo.size:
            self._line_vao.release()
            self._line_vbo.release()
            self._line_vbo = ctx.buffer(reserve=max(arr.nbytes, self._line_vbo.size * 2), dynamic=True)
            self._line_vao = ctx.vertex_array(self._line_prog, [(self._line_vbo, "2f 4f 1f", "in_pos", "in_col", "in_depth")])
        self._line_vbo.write(arr)
        if depth_test:
            ctx.enable(moderngl.DEPTH_TEST)
            ctx.depth_func = "<="
        else:
            ctx.disable(moderngl.DEPTH_TEST)
        ctx.depth_mask = False
        ctx.enable(moderngl.BLEND)
        ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA, moderngl.ZERO, moderngl.ONE)
        self._line_vao.render(moderngl.TRIANGLES, vertices=len(rows))

    def _draw_quad_batch(self, r, pdepth_tex, batch, additive):
        if not batch:
            return
        import moderngl
        ctx = self.ctx
        pdepth_tex.use(location=_PDEPTH_UNIT)
        self._spr_prog["u_res"].value = (float(r.w), float(r.h))
        self._spr_prog["u_uv_scale"].value = getattr(r, "_uv_scale", (1.0, 1.0))
        self._spr_prog["u_pdepth"].value = _PDEPTH_UNIT
        n = len(batch)
        arr = np.empty((n * 6, 22), dtype=np.float32)
        arr[:, 0:2] = np.tile(_CORNERS, (n, 1))
        for i, row in enumerate(batch):
            arr[i * 6:(i + 1) * 6, 2:22] = row
        if arr.nbytes > self._spr_vbo.size:
            self._spr_vao.release()
            self._spr_vbo.release()
            self._spr_vbo = ctx.buffer(reserve=max(arr.nbytes, self._spr_vbo.size * 2), dynamic=True)
            self._spr_vao = ctx.vertex_array(
                self._spr_prog,
                [(self._spr_vbo, "2f 4f 4f 4f 4f 4f",
                  "in_corner", "in_rect", "in_col", "in_core", "in_params", "in_occ")],
            )
        self._spr_vbo.write(arr)
        ctx.enable(moderngl.DEPTH_TEST)
        ctx.depth_func = "<="
        ctx.depth_mask = False
        ctx.enable(moderngl.BLEND)
        if additive:
            ctx.blend_func = (moderngl.ONE, moderngl.ONE, moderngl.ZERO, moderngl.ONE)
        else:
            ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA, moderngl.ZERO, moderngl.ONE)
        self._spr_vao.render(moderngl.TRIANGLES, vertices=n * 6)

    def _queue_surface_quad(self, r, pdepth_tex, key, surf, x_px, y_px, w_px, h_px, additive,
                            depth_enc, depth_test=True, gain=1.0, flip_x=False,
                            phys_bot=-1.0, phys_top=-1.0):
        slots = self._surf_slots
        slot = slots.get(key)
        if slot is None or self._surf_cache[key][0] != surf.get_size():
            if slot is not None or len(slots) >= _SURF_TEX:
                self._flush_surface_quads(r, pdepth_tex, depth_test)
            slot = slots[key] = len(slots)
            self._surf_tex(key, surf).use(location=_SURF_UNIT + slot)
        hw, hh = r.w * 0.5, r.h * 0.5
        self._surf_rows.append((
            x_px / hw - 1.0, 1.0 - y_px / hh, (x_px + w_px) / hw - 1.0, 1.0 - (y_px + h_px) / hh,
            1.0 if flip_x else 0.0, depth_enc, 1.0 if additive else 0.0, gain,
            phys_bot, phys_top if phys_top >= 0.0 else phys_bot, slot))

    def _flush_surface_quads(self, r, pdepth_tex, depth_test):
        """Draw the queued surface sprites, in order, with one call."""
        rows = self._surf_rows
        if not rows:
            return
        import moderngl
        ctx = self.ctx
        data = np.array(rows, dtype=np.float32)
        if data.nbytes > self._surf_vbo.size:
            self._surf_vao.release()
            self._surf_vbo.release()
            self._surf_vbo = ctx.buffer(reserve=data.nbytes * 2, dynamic=True)
            self._surf_vao = self._surf_vertex_array()
        self._surf_vbo.orphan()
        self._surf_vbo.write(data)
        pdepth_tex.use(location=_PDEPTH_UNIT)
        self._surf_prog["u_uv_scale"].value = getattr(r, "_uv_scale", (1.0, 1.0))
        if depth_test:
            ctx.enable(moderngl.DEPTH_TEST)
            ctx.depth_func = "<="
        else:
            ctx.disable(moderngl.DEPTH_TEST)
        ctx.depth_mask = False
        ctx.enable(moderngl.BLEND)
        ctx.blend_func = (moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA, moderngl.ZERO, moderngl.ONE)
        self._surf_vao.render(moderngl.TRIANGLE_STRIP, vertices=4, instances=len(rows))
        rows.clear()
        self._surf_slots.clear()

    def render(self, r, color_fbo, pdepth_tex, gpu_items, overlay=False):
        if not gpu_items:
            return
        import moderngl
        ctx = self.ctx
        color_fbo.use()
        w, h = r.w, r.h
        ctx.viewport = (0, 0, w, h)
        hdr_scale = 1.0 if not getattr(r, "hdr", False) else 1.35
        items = sorted(gpu_items, key=lambda it: it[0])

        line_depth_rows, line_nodepth_rows = [], []
        alpha_quads, add_quads = [], []

        for _key, kind, d in items:
            if kind == "line":
                col, width, scr, layer = d
                if len(scr) >= 2:
                    enc = r._enc(layer, 0.0) - 1e-6
                    segs = [(scr[0], scr[1], col, width)]
                    if overlay:
                        line_nodepth_rows.extend(self._emit_line_quads(w, h, segs, enc))
                    else:
                        line_depth_rows.extend(self._emit_line_quads(w, h, segs, enc))
                continue
            if kind == "lines":
                segs, layer, depth_test = d
                if segs:
                    enc = r._enc(layer, 0.0) - 1e-6
                    target = line_nodepth_rows if (overlay or not depth_test) else line_depth_rows
                    target.extend(self._emit_line_quads(w, h, segs, enc))
                continue

            fn, sx, sy, scale, z, layer, zeff = d[:7]
            enc = r._enc(layer, zeff) - 1e-6

            lines_fn = getattr(fn, "_gl_lines", None)
            if lines_fn is not None:
                segs = lines_fn(sx, sy, scale, z)
                if segs:
                    line_depth_rows.extend(self._emit_line_quads(w, h, segs, enc))
                continue

            surf_fn = getattr(fn, "_gl_surf", None)
            if surf_fn is not None:
                # Sprites queued before these quads come first, then the quads
                if alpha_quads or add_quads:
                    self._flush_surface_quads(r, pdepth_tex, not overlay)
                if alpha_quads:
                    self._draw_quad_batch(r, pdepth_tex, alpha_quads, False)
                    alpha_quads.clear()
                if add_quads:
                    self._draw_quad_batch(r, pdepth_tex, add_quads, True)
                    add_quads.clear()
                entries = surf_fn(sx, sy, scale, z)
                if entries:
                    for entry in entries:
                        key_s, surf, x0, y0, wp, hp, additive = entry[:7]
                        gain = entry[7] if len(entry) > 7 else 1.0
                        flip_x = bool(entry[8]) if len(entry) > 8 else False
                        p_bot = float(entry[9]) if len(entry) > 9 else -1.0
                        p_top = float(entry[10]) if len(entry) > 10 else p_bot
                        if wp > 0 and hp > 0:
                            self._queue_surface_quad(
                                r, pdepth_tex, key_s, surf, x0, y0, wp, hp, additive, enc,
                                depth_test=not overlay, gain=gain, flip_x=flip_x,
                                phys_bot=p_bot, phys_top=p_top,
                            )
                continue

            spec = getattr(fn, "_gl_spec", None)
            if spec is None:
                continue
            skind = spec["kind"]
            if skind == "noop":
                continue
            is_light = bool(getattr(fn, "light", False))
            is_soft = bool(getattr(fn, "light_soft", False))
            occ_bias = float(getattr(fn, "occ_bias", 0.45 if is_light else 0.18))
            occ_lim = max(0.0, float(zeff) - occ_bias)

            if skind == "blob":
                if not getattr(r, "blob_shadows", True) and not spec.get("hard"):
                    continue
                if "rx_px" in spec:
                    rx = max(2.0, float(spec["rx_px"]) * 0.5)
                    ry = max(1.5, float(spec["ry_px"]) * 0.5)
                else:
                    rx = max(1.0, float(spec["rx_m"]) * scale)
                    ry = max(1.0, float(spec["ry_m"]) * scale)
                if sx + rx < 0 or sx - rx > w or sy + ry < 0 or sy - ry > h:
                    continue
                col = spec.get("col", (0.0, 0.0, 0.0))
                strength = float(spec.get("strength", 0.35))
                hard = 1.0 if spec.get("hard") else 0.0
                row = (
                    float(sx), float(sy), float(rx), float(ry),
                    col[0], col[1], col[2], 1.0,
                    0.0, 0.0, 0.0, 0.0,
                    2.0, strength, 0.0, 0.0,
                    enc, occ_lim, float((2 << 2) | (2 if is_soft else 0) | (1 if is_light else 0)), hard,
                )
                alpha_quads.append(row)
                continue

            if skind == "shaft":
                sh = float(spec["height_m"]) * scale
                wbot = min(260.0, float(spec["bot_m"]) * scale)
                wtop = min(260.0, float(spec["top_m"]) * scale)
                if sh < 6.0 or wbot < 2.0:
                    continue
                cy = sy + sh * 0.5
                cx = sx + float(spec.get("sway_m", 0.0)) * scale * 0.5
                if cx + wbot < 0 or cx - wbot > w or cy + sh * 0.5 < 0 or cy - sh * 0.5 > h:
                    continue
                col = spec["col"]
                row = (
                    float(cx), float(cy), float(wbot), float(sh * 0.5),
                    col[0] / 255.0, col[1] / 255.0, col[2] / 255.0, hdr_scale,
                    0.0, 0.0, 0.0, 0.0,
                    1.0, 0.55, max(0.02, wtop / max(1.0, wbot)), 0.0,
                    enc, occ_lim, float((1 << 2) | (2 if is_soft else 0) | (1 if is_light else 0)), 0.0,
                )
                add_quads.append(row)
                continue

            # Halo
            inten = float(spec.get("intensity", 1.0))
            if inten <= 0.02:
                continue
            far_fade = spec.get("far_fade")
            air = 1.0
            if far_fade is not None:
                air = max(0.0, min(1.0, (far_fade - z) / float(spec.get("far_span", 20.0))))
            rad_m = float(spec.get("radius_m", 0.0))
            squash = float(spec.get("squash", 1.0))
            max_px = float(spec.get("max_px", 260.0))
            if "rx_m" in spec:
                rx = min(max_px, max(1.5, float(spec["rx_m"]) * scale))
                ry = min(float(spec.get("max_py", max_px)), max(1.5, float(spec["ry_m"]) * scale))
            else:
                rx = min(max_px, max(1.5, rad_m * scale))
                ry = min(float(spec.get("max_py", max_px)), max(1.5, rx * squash))
            if sx + rx < 0 or sx - rx > w or sy + ry < 0 or sy - ry > h:
                continue
            col = spec["col"]
            core = spec.get("core")
            peak = float(spec.get("peak", 1.0)) * inten * air
            core_boost = float(spec.get("core_boost", 0.0)) * inten
            if peak <= 0.01 and core_boost <= 0.01:
                continue
            hdr = float(spec.get("hdr", 1.0)) * (hdr_scale if getattr(r, "hdr", False) else 1.0)
            power = float(spec.get("power", 2.0))
            core_r = float(spec.get("core_r", 0.2))
            rim = 1.0 if spec.get("rim") else 0.0
            glow_tail = 1.0 if spec.get("m5_tail") else -1.0
            row = (
                float(sx), float(sy), float(rx), float(ry),
                col[0] / 255.0, col[1] / 255.0, col[2] / 255.0, hdr,
                (core[0] / 255.0 if core else 0.0),
                (core[1] / 255.0 if core else 0.0),
                (core[2] / 255.0 if core else 0.0),
                (core_boost if core else glow_tail),
                power, peak, core_r, rim,
                enc, occ_lim, float((2 if (is_soft or overlay) else 0) | (1 if is_light else 0)), 0.0,
            )
            add_quads.append(row)

        self._flush_surface_quads(r, pdepth_tex, not overlay)
        if alpha_quads:
            self._draw_quad_batch(r, pdepth_tex, alpha_quads, False)
        if add_quads:
            self._draw_quad_batch(r, pdepth_tex, add_quads, True)
        if line_depth_rows:
            self._draw_line_rows(line_depth_rows, depth_test=True)
        if line_nodepth_rows:
            self._draw_line_rows(line_nodepth_rows, depth_test=False)

        ctx.disable(moderngl.BLEND)
        ctx.depth_mask = True
        ctx.depth_func = "<"

    def release(self):
        for o in (self._line_vao, self._line_vbo, self._spr_vao, self._spr_vbo,
                  self._surf_vao, self._surf_vbo):
            try:
                o.release()
            except Exception:
                pass
        for _k, (_sz, tex) in self._surf_cache.items():
            try:
                tex.release()
            except Exception:
                pass
        self._surf_cache.clear()


class ParticlePass:
    """Hardware-instanced particle renderer tested against physical depth."""

    def __init__(self, ctx):
        self.ctx = ctx
        from .gles import compile_program as _compile_program
        self._prog = _compile_program(ctx, vertex_shader=_PART_VERT, fragment_shader=_PART_FRAG)
        quad = np.array((-1.0, -1.0, 1.0, -1.0, -1.0, 1.0, 1.0, 1.0), dtype=np.float32)
        self._qbo = ctx.buffer(quad.tobytes())
        self._ibo = ctx.buffer(reserve=1 << 17, dynamic=True)
        self._vao = ctx.vertex_array(
            self._prog,
            [
                (self._qbo, "2f", "in_corner"),
                (self._ibo, "3f 3f 4f 4f/i", "in_pos", "in_vel", "in_col", "in_meta"),
            ],
        )

    def render(self, r, color_fbo, pdepth_tex, chunks):
        if not chunks:
            return
        import moderngl
        data = chunks[0] if len(chunks) == 1 else np.concatenate(chunks, axis=0)
        if not len(data):
            return
        if not data.flags["C_CONTIGUOUS"]:
            data = np.ascontiguousarray(data, dtype=np.float32)
        if data.nbytes > self._ibo.size:
            old_size = self._ibo.size
            self._vao.release()
            self._ibo.release()
            self._ibo = self.ctx.buffer(reserve=max(data.nbytes, old_size * 2), dynamic=True)
            self._vao = self.ctx.vertex_array(
                self._prog,
                [
                    (self._qbo, "2f", "in_corner"),
                    (self._ibo, "3f 3f 4f 4f/i", "in_pos", "in_vel", "in_col", "in_meta"),
                ],
            )
        self._ibo.write(data)
        ctx = self.ctx
        color_fbo.use()
        ctx.viewport = (0, 0, r.w, r.h)
        pdepth_tex.use(location=_PDEPTH_UNIT)
        p = self._prog
        p["u_cam"].value = tuple(r.cam)
        p["u_right"].value = tuple(r.right)
        p["u_up"].value = tuple(r.up)
        p["u_fwd"].value = tuple(r.fwd)
        p["u_res"].value = (float(r.w), float(r.h))
        p["u_focal"].value = float(r.focal)
        p["u_near"].value = float(r.NEAR)
        p["u_far"].value = float(r._far)
        p["u_pdepth"].value = _PDEPTH_UNIT
        p["u_uv_scale"].value = getattr(r, "_uv_scale", (1.0, 1.0))
        p["u_hdr_scale"].value = 1.65 if getattr(r, "hdr", False) else 1.0

        ctx.disable(moderngl.DEPTH_TEST | moderngl.CULL_FACE)
        ctx.depth_mask = False
        ctx.enable(moderngl.BLEND)
        n = len(data)
        # Alpha pass (smoke, dust, casings, debris)
        p["u_mode"].value = 0
        ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA, moderngl.ZERO, moderngl.ONE)
        self._vao.render(moderngl.TRIANGLE_STRIP, vertices=4, instances=n)
        # Additive pass (sparks, embers)
        p["u_mode"].value = 1
        ctx.blend_func = (moderngl.ONE, moderngl.ONE, moderngl.ZERO, moderngl.ONE)
        self._vao.render(moderngl.TRIANGLE_STRIP, vertices=4, instances=n)
        ctx.disable(moderngl.BLEND)
        ctx.depth_mask = True

    def release(self):
        for o in (self._vao, self._qbo, self._ibo):
            try:
                o.release()
            except Exception:
                pass


class DecalPass:
    """Hardware-instanced ground decal renderer (blood, scorch, impacts)."""

    def __init__(self, ctx):
        self.ctx = ctx
        from .gles import compile_program as _compile_program
        self._prog = _compile_program(ctx, vertex_shader=_DECAL_VERT, fragment_shader=_DECAL_FRAG)
        quad = np.array((-1.0, -1.0, 1.0, -1.0, -1.0, 1.0, 1.0, 1.0), dtype=np.float32)
        self._qbo = ctx.buffer(quad.tobytes())
        self._ibo = ctx.buffer(reserve=1 << 16, dynamic=True)
        self._vao = ctx.vertex_array(
            self._prog,
            [
                (self._qbo, "2f", "in_corner"),
                (self._ibo, "3f 2f 4f 2f/i", "in_pos", "in_meta", "in_col", "in_extra"),
            ],
        )

    def render(self, r, color_fbo, pdepth_tex, chunks):
        if not chunks:
            return
        import moderngl
        data = chunks[0] if len(chunks) == 1 else np.concatenate(chunks, axis=0)
        if not len(data):
            return
        if not data.flags["C_CONTIGUOUS"]:
            data = np.ascontiguousarray(data, dtype=np.float32)
        if data.nbytes > self._ibo.size:
            old_size = self._ibo.size
            self._vao.release()
            self._ibo.release()
            self._ibo = self.ctx.buffer(reserve=max(data.nbytes, old_size * 2), dynamic=True)
            self._vao = self.ctx.vertex_array(
                self._prog,
                [
                    (self._qbo, "2f", "in_corner"),
                    (self._ibo, "3f 2f 4f 2f/i", "in_pos", "in_meta", "in_col", "in_extra"),
                ],
            )
        self._ibo.write(data)
        ctx = self.ctx
        color_fbo.use()
        ctx.viewport = (0, 0, r.w, r.h)
        pdepth_tex.use(location=_PDEPTH_UNIT)
        p = self._prog
        p["u_cam"].value = tuple(r.cam)
        p["u_right"].value = tuple(r.right)
        p["u_up"].value = tuple(r.up)
        p["u_fwd"].value = tuple(r.fwd)
        p["u_focal"].value = float(r.focal)
        p["u_hw"].value = float(r.w * 0.5)
        p["u_hh"].value = float(r.h * 0.5)
        p["u_near"].value = float(r.NEAR)
        p["u_far"].value = float(r._far)
        p["u_pdepth"].value = _PDEPTH_UNIT
        p["u_uv_scale"].value = getattr(r, "_uv_scale", (1.0, 1.0))
        ctx.disable(moderngl.DEPTH_TEST | moderngl.CULL_FACE)
        ctx.depth_mask = False
        ctx.enable(moderngl.BLEND)
        ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA, moderngl.ZERO, moderngl.ONE)
        self._vao.render(moderngl.TRIANGLE_STRIP, vertices=4, instances=len(data))
        ctx.disable(moderngl.BLEND)
        ctx.depth_mask = True

    def release(self):
        for o in (self._vao, self._qbo, self._ibo):
            try:
                o.release()
            except Exception:
                pass