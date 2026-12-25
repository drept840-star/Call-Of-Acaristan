"""GPU HDR bloom, grading, 2.5D lightmap, Bayer dither and crisp upscale (Phase 1).

Runs completely inside the GL context and performs one final readback at the
target display resolution, replacing CPU apply_lut, CPU grade3d lightmaps,
CPU vignette/grain, and CPU present_crisp 2x upscales.
"""
from collections import OrderedDict
import math
import os

import numpy as np
import pygame

from . import look

__all__ = ["PostPipeline"]

_FULL_VERT = """#version 330
in vec2 in_pos;
out vec2 v_uv;
void main() {
    v_uv = in_pos * 0.5 + 0.5;
    gl_Position = vec4(in_pos, 0.0, 1.0);
}
"""

_MRT_CLEAR_FRAG = """#version 330
uniform vec4 u_color;
layout(location = 0) out vec4 f_color;
layout(location = 1) out vec4 f_aux;
layout(location = 2) out float f_pdepth;
void main() {
    f_color = u_color;
    f_aux = vec4(0.5, 0.5, 1.0, 0.0);
    f_pdepth = 1000.0;
}
"""

_MRT_CLEAR_MOBILE_FRAG = """#version 330
uniform vec4 u_color;
layout(location = 0) out vec4 f_color;
layout(location = 1) out highp float f_pdepth;
void main() {
    f_color = u_color;
    f_pdepth = 1000.0;
}
"""

_DEPTH_CLEAR_FRAG = """#version 330
void main() {
    gl_FragDepth = 1.0;
}
"""

_COVER_VERT = """#version 330
in vec2 in_pos;
void main() { gl_Position = vec4(in_pos, 1.0, 1.0); }
"""

_COVER_FRAG = """#version 330
out vec4 f_color;
void main() { f_color = vec4(0.5, 0.5, 1.0, 0.25); }
"""

_BG_UPLOAD_FRAG = """#version 330
in vec2 v_uv;
uniform sampler2D u_bg;
uniform bool u_raw;
layout(location = 0) out vec4 f_color;
layout(location = 1) out vec4 f_aux;
layout(location = 2) out float f_pdepth;
void main() {
    // u_raw: texture holds the surface's own top-down BGRX bytes
    vec4 c = texture(u_bg, u_raw ? vec2(v_uv.x, 1.0 - v_uv.y) : v_uv);
    f_color = u_raw ? vec4(c.bgr, 1.0) : c;
    f_aux = vec4(0.5, 0.5, 1.0, 0.0);
    f_pdepth = 1000.0;
}
"""

_BG_UPLOAD_MOBILE_FRAG = """#version 330
in highp vec2 v_uv;
uniform sampler2D u_bg;
uniform bool u_raw;
layout(location = 0) out vec4 f_color;
layout(location = 1) out highp float f_pdepth;
void main() {
    vec4 c = texture(u_bg, u_raw ? vec2(v_uv.x, 1.0 - v_uv.y) : v_uv);
    f_color = u_raw ? vec4(c.bgr, 1.0) : c;
    f_pdepth = 1000.0;
}
"""

_BRIGHT_FRAG = """#version 330
in vec2 v_uv;
uniform sampler2D u_src;
uniform vec2 u_uv_scale;
uniform float u_knee;
uniform float u_cap;
out vec4 f_color;
void main() {
    vec3 c = texture(u_src, v_uv * u_uv_scale).rgb;
    float luma = dot(c, vec3(0.2126, 0.7152, 0.0722));
    float excess = max(0.0, luma - u_knee);
    float w = excess / max(luma, 1e-4);
    vec3 outc = min(vec3(u_cap), c * w * 1.35);
    f_color = vec4(outc, 1.0);
}
"""

_BLUR_FRAG = """#version 330
in vec2 v_uv;
uniform sampler2D u_src;
uniform vec2 u_step;
out vec4 f_color;
void main() {
    vec3 sum = texture(u_src, v_uv).rgb * 0.227027;
    sum += texture(u_src, v_uv + u_step * 1.384615).rgb * 0.316216;
    sum += texture(u_src, v_uv - u_step * 1.384615).rgb * 0.316216;
    sum += texture(u_src, v_uv + u_step * 3.230769).rgb * 0.070270;
    sum += texture(u_src, v_uv - u_step * 3.230769).rgb * 0.070270;
    f_color = vec4(sum, 1.0);
}
"""

_LM_QUAD_VERT = """#version 330
in vec2 in_corner;      // -1..1
in vec4 in_rect;        // cx, cy, rx, ry in 0..1 UV space
in vec4 in_col;         // rgb (0..2+), kind (0=pool, 1=glow, 2=reflect, 3=cone, 4=cap)
in vec4 in_cone;        // cos_a, sin_a, reach_uv, body_uv
out vec2 v_q;
flat out vec4 v_col;
flat out vec4 v_cone;
void main() {
    vec2 uv = in_rect.xy + in_corner * in_rect.zw;
    gl_Position = vec4(uv * 2.0 - 1.0, 0.0, 1.0);
    v_q = in_corner;
    v_col = in_col;
    v_cone = in_cone;
}
"""

_LM_QUAD_FRAG = """#version 330
in vec2 v_q;
flat in vec4 v_col;
flat in vec4 v_cone;
out vec4 f_color;
void main() {
    int kind = int(v_col.a + 0.5);
    if (kind == 4) {
        f_color = vec4(v_col.rgb, 1.0);
        return;
    }
    if (kind == 3) {
        // Directional flashlight cone
        vec2 p = v_q * v_cone.z;
        float fwd = p.x * v_cone.x + p.y * v_cone.y;
        float lat = -p.x * v_cone.y + p.y * v_cone.x;
        float dist = length(p);
        float cone_r = dist / max(1e-3, v_cone.z);
        float ang_r = abs(lat) / max(2.5, fwd * 0.48 + 2.5);
        float ci = (fwd > -1.5 && cone_r < 1.0 && ang_r < 1.0)
            ? 0.86 * pow(max(0.0, 1.0 - cone_r), 1.3) * pow(max(0.0, 1.0 - ang_r * ang_r), 1.6)
            : 0.0;
        float br = dist / 12.0;
        float bi = br < 1.0 ? 0.34 * pow(max(0.0, 1.0 - br * br), 1.6) : 0.0;
        float tot = max(ci, bi);
        if (tot <= 0.005) discard;
        f_color = vec4(v_col.rgb * tot, 0.0);
        return;
    }
    float d2 = dot(v_q, v_q);
    if (d2 >= 1.0) discard;
    float f = 0.0;
    if (kind == 1) {
        f = clamp(0.38 * exp(-d2 * 3.0) * (1.0 - d2) + 0.72 * exp(-d2 * 16.0), 0.0, 1.0);
    } else if (kind == 2) {
        float ripple = 0.56 + 0.44 * sin((v_q.y * 64.0 + 64.0) * 0.72 + (v_q.x * 64.0 + 64.0) * 0.14);
        f = ripple * exp(-v_q.x * v_q.x * 3.8) * pow(1.0 - d2, 1.35);
    } else {
        f = exp(-d2 * 2.1) * pow(1.0 - d2, 1.35);
    }
    f_color = vec4(v_col.rgb * f, 0.0);
}
"""

_SSAO_FRAG = """#version 330
in vec2 v_uv;
uniform sampler2D u_pdepth;
uniform sampler2D u_aux;
uniform vec2 u_uv_scale;
uniform float u_focal, u_hw, u_hh;
uniform int u_taps;
out vec4 f_color;

float ign(vec2 px) {
    return fract(52.9829189 * fract(dot(px, vec2(0.06711056, 0.00583715))));
}

void main() {
    vec2 tuv = v_uv * u_uv_scale;
    float d = texture(u_pdepth, tuv).r;
    if (d >= 900.0) {
        f_color = vec4(1.0);
        return;
    }
    vec4 aux = texture(u_aux, tuv);
    if (aux.a > 0.90) {
        f_color = vec4(1.0);
        return;
    }
    vec3 n = normalize(aux.rgb * 2.0 - 1.0);
    vec2 ndc = v_uv * 2.0 - 1.0;
    vec3 P = vec3(ndc.x * (u_hw / u_focal) * d, ndc.y * (u_hh / u_focal) * d, d);
    vec3 up_v = abs(n.y) < 0.9 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0);
    vec3 T = normalize(cross(up_v, n));
    vec3 B = cross(n, T);
    float rad = clamp(0.42 + d * 0.022, 0.42, 1.05);
    float bias = 0.035 + 0.0022 * d;
    float rot = ign(gl_FragCoord.xy) * 6.2831853;
    float occ = 0.0;
    for (int i = 0; i < 12; i++) {
        if (i >= u_taps) break;
        float fi = float(i) + 0.5;
        float ang = fi * 2.399963 + rot;
        float rr = sqrt(fi / float(u_taps));
        float hz = mix(0.22, 0.92, fract(fi * 0.618034));
        vec3 hdir = normalize(vec3(cos(ang) * rr, sin(ang) * rr, hz));
        vec3 sdir = T * hdir.x + B * hdir.y + n * hdir.z;
        vec3 S = P + sdir * (rad * (0.25 + 0.75 * rr));
        if (S.z <= 0.1) continue;
        vec2 suv = vec2((S.x / S.z) * (u_focal / u_hw) * 0.5 + 0.5,
                        (S.y / S.z) * (u_focal / u_hh) * 0.5 + 0.5);
        if (any(lessThan(suv, vec2(0.0))) || any(greaterThan(suv, vec2(1.0)))) continue;
        float sd = texture(u_pdepth, suv * u_uv_scale).r;
        float rc = smoothstep(0.0, 1.0, rad / max(0.05, abs(P.z - sd)));
        occ += (sd < S.z - bias ? 1.0 : 0.0) * rc;
    }
    float ao = pow(clamp(1.0 - occ / float(max(1, u_taps)), 0.0, 1.0), 1.45);
    f_color = vec4(ao, ao, ao, 1.0);
}
"""

_SSAO_BLUR_FRAG = """#version 330
in vec2 v_uv;
uniform sampler2D u_ssao;
uniform sampler2D u_pdepth;
uniform sampler2D u_aux;
uniform vec2 u_step;
uniform vec2 u_uv_scale;
out vec4 f_color;

const float GW[5] = float[5](0.0625, 0.25, 0.375, 0.25, 0.0625);

void main() {
    vec2 tuv = v_uv * u_uv_scale;
    float d0 = texture(u_pdepth, tuv).r;
    if (d0 >= 900.0) {
        f_color = vec4(1.0);
        return;
    }
    vec3 n0 = normalize(texture(u_aux, tuv).rgb * 2.0 - 1.0);
    float sum = 0.0, wsum = 0.0;
    for (int k = -2; k <= 2; k++) {
        vec2 uv = clamp(tuv + u_step * float(k), vec2(0.0), u_uv_scale);
        float d = texture(u_pdepth, uv).r;
        vec3 n = normalize(texture(u_aux, uv).rgb * 2.0 - 1.0);
        float w = GW[k + 2] * exp(-abs(d - d0) * 2.6) * pow(max(0.0, dot(n, n0)), 4.0);
        w = max(0.0005, w);
        sum += texture(u_ssao, uv).r * w;
        wsum += w;
    }
    float ao = sum / max(1e-4, wsum);
    f_color = vec4(ao, ao, ao, 1.0);
}
"""

_VOL_FRAG = """#version 330
in vec2 v_uv;
uniform sampler2D u_pdepth;
uniform sampler2DShadow u_spot_tex0, u_spot_tex1;
uniform sampler2DShadow u_sh_tex;
uniform vec2 u_uv_scale;
uniform vec3 u_cam, u_right, u_up, u_fwd;
uniform float u_focal, u_hw, u_hh;
uniform int u_steps, u_spot_n;
uniform vec3 u_spot_cam[2], u_spot_right[2], u_spot_up[2], u_spot_fwd[2];
uniform float u_spot_tan[2], u_spot_near[2], u_spot_far[2];
uniform vec4 u_spot_col[2];   // rgb (0..1) + intensity
uniform float u_spot_cone[2];
uniform float u_vol_dens, u_sun_vol;
uniform bool u_sh_on;
uniform vec3 u_sh_cam, u_sh_right, u_sh_up, u_sh_fwd, u_sun_col;
uniform float u_sh_half, u_sh_far;
out vec4 f_color;

float ign(vec2 px) {
    return fract(52.9829189 * fract(dot(px, vec2(0.06711056, 0.00583715))));
}

float hg_phase(float cos_t, float g) {
    float g2 = g * g;
    return (1.0 - g2) / (4.0 * 3.1415926 * pow(max(0.05, 1.0 + g2 - 2.0 * g * cos_t), 1.5));
}

float sample_spot_sh(int slot, vec3 wp) {
    vec3 sc = (slot == 0) ? u_spot_cam[0] : u_spot_cam[1];
    vec3 sf = (slot == 0) ? u_spot_fwd[0] : u_spot_fwd[1];
    vec3 sr = (slot == 0) ? u_spot_right[0] : u_spot_right[1];
    vec3 su = (slot == 0) ? u_spot_up[0] : u_spot_up[1];
    float stan = (slot == 0) ? u_spot_tan[0] : u_spot_tan[1];
    float N = (slot == 0) ? u_spot_near[0] : u_spot_near[1];
    float F = (slot == 0) ? u_spot_far[0] : u_spot_far[1];
    vec3 d = wp - sc;
    float z = dot(d, sf);
    if (z <= N || z >= F) return 0.0;
    float t = stan * z;
    vec2 uv = vec2(dot(d, sr), dot(d, su)) / t * 0.5 + 0.5;
    if (any(lessThan(uv, vec2(0.0))) || any(greaterThan(uv, vec2(1.0)))) return 0.0;
    float ref = 0.5 + 0.5 * ((F + N) - 2.0 * F * N / max(N + 0.001, z)) / (F - N);
    return (slot == 0) ? texture(u_spot_tex0, vec3(uv, ref)) : texture(u_spot_tex1, vec3(uv, ref));
}

void main() {
    vec2 tuv = v_uv * u_uv_scale;
    float d_raw = texture(u_pdepth, tuv).r;
    float max_d = min(d_raw >= 900.0 ? 44.0 : d_raw, 44.0);
    if (max_d <= 0.35 || u_steps <= 0) {
        f_color = vec4(0.0, 0.0, 0.0, 1.0);
        return;
    }
    vec2 ndc = v_uv * 2.0 - 1.0;
    vec3 ray_v = normalize(vec3(ndc.x * (u_hw / u_focal), ndc.y * (u_hh / u_focal), 1.0));
    vec3 ray_w = normalize(u_right * ray_v.x + u_up * ray_v.y + u_fwd * ray_v.z);
    float ray_len = max_d / max(0.25, ray_v.z);
    float step_len = ray_len / float(u_steps);
    float jit = ign(gl_FragCoord.xy);
    vec3 acc = vec3(0.0);

    for (int i = 0; i < 16; i++) {
        if (i >= u_steps) break;
        float dist = (float(i) + jit) * step_len;
        vec3 wp = u_cam + ray_w * dist;

        if (u_vol_dens > 0.005) {
            for (int s = 0; s < 2; s++) {
                if (s >= u_spot_n) break;
                vec3 lv = wp - u_spot_cam[s];
                float ld = length(lv);
                float rng = u_spot_far[s];
                if (ld <= u_spot_near[s] || ld >= rng) continue;
                vec3 L = lv / ld;
                float ca = dot(L, u_spot_fwd[s]);
                if (ca <= u_spot_cone[s]) continue;
                float cone_k = smoothstep(u_spot_cone[s], min(0.995, u_spot_cone[s] + 0.14), ca);
                float att = pow(1.0 - ld / rng, 1.55) * cone_k;
                if (att <= 0.002) continue;
                float vis = sample_spot_sh(s, wp);
                if (vis <= 0.01) continue;
                float ph = 0.38 + 1.85 * hg_phase(dot(ray_w, L), 0.58);
                acc += u_spot_col[s].rgb * (u_spot_col[s].a * att * vis * ph * u_vol_dens * step_len * 0.085);
            }
        }
        if (u_sun_vol > 0.005 && u_sh_on) {
            vec3 sd = wp - u_sh_cam;
            vec2 suv = vec2(dot(sd, u_sh_right), dot(sd, u_sh_up)) / u_sh_half * 0.5 + 0.5;
            if (all(greaterThan(suv, vec2(0.01))) && all(lessThan(suv, vec2(0.99)))) {
                float sref = dot(sd, u_sh_fwd) / u_sh_far;
                float svis = texture(u_sh_tex, vec3(suv, sref));
                float ph = 0.25 + 1.4 * hg_phase(dot(ray_w, -u_sh_fwd), 0.58);
                float h_att = exp(-max(0.0, wp.y) * 0.09);
                acc += u_sun_col * (svis * ph * h_att * u_sun_vol * step_len * 0.022);
            }
        }
    }
    f_color = vec4(min(vec3(1.6), acc), 1.0);
}
"""

_VOL_BLUR_FRAG = """#version 330
in vec2 v_uv;
uniform sampler2D u_vol;
uniform sampler2D u_pdepth;
uniform vec2 u_texel;
uniform vec2 u_uv_scale;
out vec4 f_color;
void main() {
    vec2 tuv = v_uv * u_uv_scale;
    float d0 = texture(u_pdepth, tuv).r;
    vec3 sum = vec3(0.0);
    float wsum = 0.0;
    for (int y = -1; y <= 1; y++) {
        for (int x = -1; x <= 1; x++) {
            vec2 uv = clamp(tuv + vec2(float(x), float(y)) * u_texel, vec2(0.0), u_uv_scale);
            float d = texture(u_pdepth, uv).r;
            float w = exp(-abs(min(d, 80.0) - min(d0, 80.0)) * 0.35);
            sum += texture(u_vol, uv).rgb * w;
            wsum += w;
        }
    }
    f_color = vec4(sum / max(1e-4, wsum), 1.0);
}
"""

_ATMOS_FRAG = """#version 330
in vec2 v_uv;
uniform sampler2D u_hdr;
uniform sampler2D u_aux;
uniform sampler2D u_pdepth;
uniform sampler2D u_ssao;
uniform sampler2D u_pl_tex;
uniform sampler2D u_vol;
uniform vec2 u_uv_scale;
uniform vec3 u_cam, u_right, u_up, u_fwd;
uniform float u_focal, u_hw, u_hh;
uniform float u_ssao_str, u_wet, u_marble, u_time, u_rain_ripples;
uniform int u_ssr_steps, u_pl_n;
uniform bool u_vol_on, u_upgrade;
uniform vec3 u_sky_col, u_hf_col;
uniform vec4 u_hf_params; // density, base_y, falloff, max_opacity
out vec4 f_color;

float hash12(vec2 p) {
    vec3 p3 = fract(p.xyx * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float vnoise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float rain_ripple(vec2 wp, float t) {
    vec2 cell = floor(wp * 1.45);
    vec2 f = fract(wp * 1.45) - 0.5;
    float h = hash12(cell);
    float ph = fract(t * (0.85 + 0.45 * h) + h * 7.1);
    vec2 c = (vec2(hash12(cell + 3.1), hash12(cell + 7.7)) - 0.5) * 0.45;
    float r = length(f - c);
    float ring = sin((r - ph * 0.46) * 42.0) * exp(-abs(r - ph * 0.46) * 18.0) * (1.0 - ph);
    return ring;
}

void main() {
    vec2 tuv = v_uv * u_uv_scale;
    vec4 base = texture(u_hdr, tuv);
    float d = texture(u_pdepth, tuv).r;
    vec3 vol_add = u_vol_on ? texture(u_vol, tuv).rgb : vec3(0.0);
    if (d >= 900.0) {
        f_color = vec4(base.rgb + vol_add, base.a);
        return;
    }
    vec4 aux = texture(u_aux, tuv);
    float mat = aux.a;
    vec3 vn = normalize(aux.rgb * 2.0 - 1.0);
    vec2 ndc = v_uv * 2.0 - 1.0;
    vec3 P = vec3(ndc.x * (u_hw / u_focal) * d, ndc.y * (u_hh / u_focal) * d, d);
    vec3 W = u_cam + u_right * P.x + u_up * P.y + u_fwd * P.z;
    vec3 col = base.rgb;

    if (u_ssao_str > 0.01 && mat < 0.90) {
        float ao = texture(u_ssao, tuv).r;
        float str = (mat > 0.65 && mat < 0.85) ? u_ssao_str * 0.42 : u_ssao_str;
        col *= mix(1.0, ao, str);
    }

    bool is_refl = (mat > 0.38 && mat < 0.62);
    if (is_refl && (u_wet > 0.02 || u_marble > 0.02)) {
        vec3 wn = normalize(u_right * vn.x + u_up * vn.y + u_fwd * vn.z);
        float pud = 0.0;
        if (u_wet > 0.02) {
            if (u_upgrade) {
                float p1 = vnoise2(W.xz * 0.24);
                float p2 = vnoise2(W.xz * 0.62 + vec2(11.3, 5.7));
                pud = smoothstep(0.42, 0.72, (p1 * 0.65 + p2 * 0.35) * (0.68 + 0.38 * u_wet));
            } else {
                float n1 = sin(W.x * 0.43 + sin(W.z * 0.35)) * 0.5 + 0.5;
                float n2 = cos(W.z * 0.59 - sin(W.x * 0.51)) * 0.5 + 0.5;
                pud = smoothstep(0.46, 0.74, (n1 * 0.55 + n2 * 0.45) * (0.65 + 0.35 * u_wet));
            }
        }
        float refl_w = max(u_marble * 0.44, pud * u_wet * 0.78 + u_wet * 0.14);
        vec3 Nw = wn;
        if (u_wet > 0.10 && pud > 0.05) {
            float rip = sin(W.x * 9.5 + u_time * 4.2) * cos(W.z * 9.5 - u_time * 3.7) * 0.024;
            if (u_upgrade && u_rain_ripples > 0.01) {
                rip += rain_ripple(W.xz, u_time) * 0.042 * u_rain_ripples;
            }
            Nw = normalize(wn + vec3(rip * pud, 0.0, -rip * pud));
        }
        vec3 Nv = normalize(vec3(dot(Nw, u_right), dot(Nw, u_up), dot(Nw, u_fwd)));
        vec3 V = normalize(P);
        vec3 R = reflect(V, Nv);
        vec3 ssr_col = vec3(0.0);
        float ssr_hit = 0.0;
        if (u_ssr_steps > 0 && refl_w > 0.08 && R.z > -0.82) {
            float step_m = clamp(d * 0.045, 0.22, 0.72);
            float jit = hash12(gl_FragCoord.xy);
            vec3 prev_ray = P;
            vec3 ray = P + R * (step_m * (0.35 + 0.65 * jit));
            for (int s = 0; s < 12; s++) {
                if (s >= u_ssr_steps || ray.z <= 0.15) break;
                vec2 ruv = vec2((ray.x / ray.z) * (u_focal / u_hw) * 0.5 + 0.5,
                                (ray.y / ray.z) * (u_focal / u_hh) * 0.5 + 0.5);
                if (any(lessThan(ruv, vec2(0.01))) || any(greaterThan(ruv, vec2(0.99)))) break;
                float sd = texture(u_pdepth, ruv * u_uv_scale).r;
                float diff = ray.z - sd;
                if (diff > 0.02 && diff < step_m * 2.4 && sd < 900.0) {
                    vec2 hit_uv = ruv;
                    if (u_upgrade) {
                        // 3-step binary refinement removes staircasing on wet streets & marble
                        vec3 lo = prev_ray;
                        vec3 hi = ray;
                        for (int b = 0; b < 3; b++) {
                            vec3 mid = (lo + hi) * 0.5;
                            vec2 muv = vec2((mid.x / mid.z) * (u_focal / u_hw) * 0.5 + 0.5,
                                            (mid.y / mid.z) * (u_focal / u_hh) * 0.5 + 0.5);
                            if (all(greaterThan(muv, vec2(0.005))) && all(lessThan(muv, vec2(0.995)))) {
                                float msd = texture(u_pdepth, muv * u_uv_scale).r;
                                if (mid.z - msd > 0.01) {
                                    hi = mid;
                                    hit_uv = muv;
                                } else {
                                    lo = mid;
                                }
                            }
                        }
                    }
                    float edge = smoothstep(0.01, 0.10, min(min(hit_uv.x, 1.0 - hit_uv.x), min(hit_uv.y, 1.0 - hit_uv.y)));
                    ssr_col = texture(u_hdr, hit_uv * u_uv_scale).rgb;
                    ssr_hit = edge * (1.0 - float(s) / float(u_ssr_steps + 1));
                    break;
                }
                prev_ray = ray;
                ray += R * step_m;
                step_m *= 1.12;
            }
        }
        vec3 spec_col = vec3(0.0);
        vec3 Vw = normalize(u_cam - W);
        vec3 Rw = reflect(-Vw, Nw);
        for (int i = 0; i < 64; i++) {
            if (i >= u_pl_n) break;
            vec4 p0 = texelFetch(u_pl_tex, ivec2(i, 0), 0);
            vec4 c0 = texelFetch(u_pl_tex, ivec2(i, 1), 0);
            vec4 d0 = texelFetch(u_pl_tex, ivec2(i, 2), 0);
            vec3 lv = p0.xyz - W;
            float ld = length(lv);
            float rng = p0.w * 1.45;
            if (ld >= rng || ld < 0.05) continue;
            vec3 L = lv / ld;
            float fall = pow(max(0.0, 1.0 - ld / rng), 1.8) * c0.w;
            if (d0.w > -0.5) {
                float ca = dot(-L, d0.xyz);
                if (ca <= d0.w) continue;
                fall *= min(1.0, (ca - d0.w) / 0.12);
            }
            float sp = pow(max(0.0, dot(Rw, L)), mix(22.0, 68.0, max(pud, u_marble)));
            spec_col += (c0.rgb / 255.0) * (sp * fall * 0.90);
        }
        col *= (1.0 - 0.28 * pud * u_wet);
        float fres = mix(0.20, 0.72, pow(1.0 - max(0.0, dot(Vw, Nw)), 2.4));
        vec3 env = mix(u_sky_col * 0.32, ssr_col, ssr_hit);
        col += (env * fres + spec_col) * refl_w;
    }

    col += vol_add;

    if (u_hf_params.x > 0.001) {
        float dens = u_hf_params.x;
        float y0 = u_hf_params.y;
        float H = max(0.2, u_hf_params.z);
        float cap = u_hf_params.w;
        float y_top = y0 + H * 4.5;
        float ray_len = length(P);
        float layer_frac = (u_cam.y > y_top)
            ? clamp((y_top - W.y) / max(0.25, u_cam.y - W.y), 0.0, 1.0)
            : 1.0;
        float h_fac = exp(-max(0.0, W.y - y0) / H);
        float hf = min(cap, 1.0 - exp(-dens * ray_len * layer_frac * h_fac));
        col = mix(col, u_hf_col, hf);
    }
    f_color = vec4(col, base.a);
}
"""

_FINAL_MOBILE_FRAG = """#version 330
in highp vec2 v_uv;
uniform sampler2D u_hdr;
uniform sampler2D u_lm, u_gbloom;
uniform sampler2D u_lut;
uniform sampler2D u_lut3d;
uniform highp vec2 u_uv_scale;
uniform float u_gamma, u_vignette, u_char_lift, u_desat;
uniform int u_vig_mode, u_rb;
uniform bool u_lut_on, u_lut3d_on, u_lm_on, u_alpha;
uniform vec3 u_lift;
out vec4 f_color;

vec3 sample_lut3d_m(vec3 c) {
    highp vec3 sc = clamp(c, 0.0, 1.0) * 15.0;
    highp float b0 = floor(sc.b);
    highp float b1 = min(15.0, b0 + 1.0);
    float fb = sc.b - b0;
    highp float u0 = (b0 * 16.0 + sc.r + 0.5) / 256.0;
    highp float u1 = (b1 * 16.0 + sc.r + 0.5) / 256.0;
    highp float v  = (sc.g + 0.5) / 16.0;
    return mix(texture(u_lut3d, vec2(u0, v)).rgb, texture(u_lut3d, vec2(u1, v)).rgb, fb);
}

void main() {
    highp vec2 uv = (u_rb > 0) ? vec2(v_uv.x, 1.0 - v_uv.y) : v_uv;
    highp vec2 suv = uv * u_uv_scale;
    vec4 base = texture(u_hdr, suv);
    vec3 col = clamp(base.rgb, 0.0, 1.0);

    if (u_lm_on) {
        vec3 lm = clamp(texture(u_lm, uv).rgb, 0.0, 1.0);
        vec3 gb = texture(u_gbloom, uv).rgb;
        if (u_char_lift > 0.01 && base.a > 0.65 && base.a < 0.85) {
            lm = min(vec3(1.0), lm * (1.0 + u_char_lift));
        }
        col = clamp(col * lm + gb + u_lift, 0.0, 1.0);
    }

    if (abs(u_gamma - 1.0) > 0.001) {
        col = pow(max(col, vec3(0.0)), vec3(u_gamma));
    }

    if (u_lut_on) {
        col = vec3(
            texture(u_lut, vec2((col.r * 255.0 + 0.5) / 256.0, 0.5)).r,
            texture(u_lut, vec2((col.g * 255.0 + 0.5) / 256.0, 0.5)).g,
            texture(u_lut, vec2((col.b * 255.0 + 0.5) / 256.0, 0.5)).b
        );
    }

    if (u_lut3d_on) {
        col = sample_lut3d_m(col);
    }

    if (u_desat > 0.005) {
        float luma = dot(col, vec3(0.299, 0.587, 0.114));
        col = mix(col, vec3(luma), u_desat);
    }

    if (u_vignette > 0.005) {
        vec2 r = (uv - 0.5) * 2.0;
        if (u_vig_mode == 2) {
            float v = max(0.0, 1.0 - u_vignette * pow(0.55 * r.x * r.x + 0.45 * r.y * r.y, 1.2));
            col *= v;
        } else {
            float d = length(r);
            float a = clamp((d - 0.62) / 0.55, 0.0, 1.0);
            col *= (1.0 - a * a * u_vignette);
        }
    }

    f_color = (u_rb == 1)
        ? vec4(col.bgr, 0.0)
        : ((u_rb == 2) ? vec4(col.rgb, 0.0) : vec4(col, u_alpha ? base.a : 1.0));
}
"""

_FINAL_FRAG = """#version 330
in vec2 v_uv;
uniform sampler2D u_hdr;
uniform sampler2D u_b0, u_b1, u_b2;
uniform sampler2D u_lm, u_gbloom;
uniform sampler2D u_lut;
uniform sampler2D u_aux;
uniform sampler2D u_pdepth;
uniform sampler2D u_lut3d;
uniform vec2 u_src_size, u_dst_size, u_uv_scale;
uniform float u_bloom, u_rolloff, u_distortion, u_gamma, u_vignette;
uniform int u_vig_mode, u_bloom_levels;
uniform float u_grain, u_grain_seed, u_dither_step, u_scanlines;
uniform bool u_lut_on, u_lut3d_on, u_lm_on, u_alpha, u_aa_on;
uniform int u_rb;            // 0 = normal RGBA, 1 = top-down BGRX, 2 = top-down RGBX
uniform float u_char_lift;
uniform float u_desat;
uniform vec3 u_lift;
uniform vec4 u_cam_fx;        // lens_rain, lens_frost, time_s, dof_strength
uniform float u_dof_focus;    // focal distance in m (0 = auto-focus center, negative = film lens)
uniform vec4 u_heat[4];       // screen (u, v, rad_uv, z_m); z_m <= 0 = off
uniform float u_heat_str[4];
uniform float u_look;          // lamp-light look (look.py): 0 = the old clamped light map
uniform float u_edge;          // silhouette light on figures
out vec4 f_color;

const float BAYER[16] = float[16](0., 8., 2., 10., 12., 4., 14., 6., 3., 11., 1., 9., 15., 7., 13., 5.);

float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float vnoise2f(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

vec3 rain_lens_layer(vec2 uv, float t, vec2 grid) {
    // Returns (du, dv, glint) for a tiled falling-droplet layer
    vec2 p = uv * grid;
    float col_h = hash12(vec2(floor(p.x), grid.x));
    p.y += t * (0.38 + 0.35 * col_h) + col_h * 11.3;
    vec2 id = floor(p);
    vec2 f = fract(p) - 0.5;
    float h = hash12(id + grid * 0.7);
    if (h < 0.58) return vec3(0.0);
    vec2 ctr = vec2((hash12(id + 3.1) - 0.5) * 0.45, (hash12(id + 7.7) - 0.5) * 0.35);
    vec2 d = (f - ctr) * vec2(1.0, 0.62);
    float r = length(d);
    float rad = 0.16 + 0.10 * fract(h * 13.7);
    float m = smoothstep(rad, rad * 0.25, r);
    // Faint vertical wet trail behind falling droplet
    float trail = smoothstep(rad * 0.45, 0.0, abs(f.x - ctr.x))
                * smoothstep(0.0, 0.45, f.y - ctr.y)
                * (1.0 - smoothstep(0.15, 0.48, f.y - ctr.y)) * 0.32;
    vec2 off = d * (m * 0.022) + vec2(0.0, trail * 0.004);
    float glint = smoothstep(rad * 0.55, rad * 0.92, r) * m * clamp(-d.y * 5.0 + 0.4, 0.0, 1.0);
    return vec3(off, glint + trail * 0.12);
}

vec2 sharp_uv(vec2 uv) {
    if (abs(u_src_size.x - u_dst_size.x) < 0.5 && abs(u_src_size.y - u_dst_size.y) < 0.5) {
        return uv;
    }
    vec2 scale = max(vec2(1.0), u_dst_size / u_src_size);
    vec2 p = uv * u_src_size - 0.5;
    vec2 texel = floor(p);
    vec2 f = p - texel;
    vec2 ff = clamp((f - 0.5) * scale + 0.5, 0.0, 1.0);
    return (texel + 0.5 + ff) / u_src_size;
}

vec3 agx_shoulder(vec3 c) {
    // Identity below 0.72 so authored dark interiors and mission LUTs stay untouched.
    // Above 0.72: AgX-inspired inset rotation + smooth highlight compression keeps
    // fireballs, sodium lamps, and crimson flares hue-faithful on their path to white.
    vec3 x = max(c, vec3(0.0));
    float peak = max(x.r, max(x.g, x.b));
    if (peak <= 0.72) return x;
    const mat3 INSET = mat3(
        0.8425, 0.0423, 0.0424,
        0.0784, 0.8785, 0.0784,
        0.0792, 0.0792, 0.8791
    );
    const mat3 OUTSET = mat3(
        1.1969, -0.0529, -0.0530,
       -0.0980,  1.1519, -0.0980,
       -0.0990, -0.0990,  1.1511
    );
    float w_hi = smoothstep(0.72, 1.35, peak);
    vec3 rot = mix(x, INSET * x, w_hi * 0.72);
    vec3 ex = max(rot - 0.72, vec3(0.0));
    vec3 comp = min(rot, vec3(0.72)) + (0.28 * ex) / (ex + 0.28);
    vec3 outc = mix(comp, OUTSET * comp, w_hi * 0.42);
    float luma = dot(max(outc, vec3(0.0)), vec3(0.2126, 0.7152, 0.0722));
    float desat = smoothstep(1.15, 4.2, peak) * 0.52;
    return clamp(mix(outc, vec3(luma), desat), 0.0, 1.0);
}

vec3 sample_lut3d(vec3 c) {
    // 16x16x16 LUT packed as a 256x16 RGB strip (16 slices of 16x16 along U)
    vec3 sc = clamp(c, 0.0, 1.0) * 15.0;
    float b0 = floor(sc.b);
    float b1 = min(15.0, b0 + 1.0);
    float fb = sc.b - b0;
    float u0 = (b0 * 16.0 + sc.r + 0.5) / 256.0;
    float u1 = (b1 * 16.0 + sc.r + 0.5) / 256.0;
    float v  = (sc.g + 0.5) / 16.0;
    return mix(texture(u_lut3d, vec2(u0, v)).rgb, texture(u_lut3d, vec2(u1, v)).rgb, fb);
}

vec3 edge_aware_fxaa(vec2 suv, vec2 uv_max, vec3 c0) {
    vec2 ts = u_uv_scale / max(u_src_size, vec2(1.0));
    vec2 uN = min(suv + vec2(0.0, ts.y), uv_max);
    vec2 uS = max(suv - vec2(0.0, ts.y), vec2(0.0));
    vec2 uE = min(suv + vec2(ts.x, 0.0), uv_max);
    vec2 uW = max(suv - vec2(ts.x, 0.0), vec2(0.0));
    float d0 = texture(u_pdepth, suv).r;
    float dN = texture(u_pdepth, uN).r;
    float dS = texture(u_pdepth, uS).r;
    float dE = texture(u_pdepth, uE).r;
    float dW = texture(u_pdepth, uW).r;
    float dmax = max(max(abs(d0 - dN), abs(d0 - dS)), max(abs(d0 - dE), abs(d0 - dW)));
    float rel_d = dmax / max(0.65, min(d0, 80.0));
    vec3 n0 = normalize(texture(u_aux, suv).rgb * 2.0 - 1.0);
    float ndiff = max(
        max(1.0 - dot(n0, normalize(texture(u_aux, uN).rgb * 2.0 - 1.0)),
            1.0 - dot(n0, normalize(texture(u_aux, uS).rgb * 2.0 - 1.0))),
        max(1.0 - dot(n0, normalize(texture(u_aux, uE).rgb * 2.0 - 1.0)),
            1.0 - dot(n0, normalize(texture(u_aux, uW).rgb * 2.0 - 1.0)))
    );
    // Gate strictly on 3D geometric silhouette/crease edges so 64x64 interior pixel textures stay crisp
    float geom_w = max(smoothstep(0.04, 0.14, rel_d), smoothstep(0.16, 0.42, ndiff));
    if (geom_w <= 0.02) return c0;

    vec3 cN = texture(u_hdr, uN).rgb;
    vec3 cS = texture(u_hdr, uS).rgb;
    vec3 cE = texture(u_hdr, uE).rgb;
    vec3 cW = texture(u_hdr, uW).rgb;
    const vec3 LUMA = vec3(0.299, 0.587, 0.114);
    float l0 = dot(c0, LUMA);
    float lN = dot(cN, LUMA), lS = dot(cS, LUMA), lE = dot(cE, LUMA), lW = dot(cW, LUMA);
    float lmin = min(l0, min(min(lN, lS), min(lE, lW)));
    float lmax = max(l0, max(max(lN, lS), max(lE, lW)));
    float lspan = lmax - lmin;
    if (lspan < max(0.035, lmax * 0.08)) return c0;

    float h_edge = abs(lN + lS - 2.0 * l0);
    float v_edge = abs(lE + lW - 2.0 * l0);
    bool is_horz = h_edge >= v_edge;
    vec2 dir = is_horz ? vec2(ts.x, 0.0) : vec2(0.0, ts.y);
    vec3 a = texture(u_hdr, clamp(suv + dir * 0.5, vec2(0.0), uv_max)).rgb;
    vec3 b = texture(u_hdr, clamp(suv - dir * 0.5, vec2(0.0), uv_max)).rgb;
    vec3 perp = is_horz ? (cN + cS) * 0.5 : (cE + cW) * 0.5;
    vec3 smoothed = (a + b) * 0.35 + perp * 0.30;
    return mix(c0, smoothed, geom_w * 0.58);
}

void main() {
    // u_rb > 0: write top-down BGRX (1) or RGBX (2) so read_into writes straight into surface
    vec2 uv = (u_rb > 0) ? vec2(v_uv.x, 1.0 - v_uv.y) : v_uv;
    vec2 fc = (u_rb > 0) ? vec2(gl_FragCoord.x, u_dst_size.y - gl_FragCoord.y) : gl_FragCoord.xy;
    if (abs(u_distortion) > 0.002) {
        vec2 r = uv * 2.0 - 1.0;
        float r2 = dot(r, r);
        uv = clamp((r * (1.0 + u_distortion * r2)) * 0.5 + 0.5, 0.0, 1.0);
    }
    vec2 uv_max = (u_uv_scale.x < 0.9999 || u_uv_scale.y < 0.9999)
        ? max(vec2(0.0), u_uv_scale - 0.5 / vec2(textureSize(u_hdr, 0)))
        : u_uv_scale;

    // Subtle heat shimmer above fires & burning wrecks (depth-gated so foreground stays crisp)
    vec2 sample_uv = uv;
    float t_fx = u_cam_fx.z;
    for (int hi = 0; hi < 4; hi++) {
        if (u_heat[hi].w <= 0.05 || u_heat_str[hi] <= 0.005) continue;
        float r_uv = max(0.02, u_heat[hi].z);
        vec2 dxy = vec2((uv.x - u_heat[hi].x) / r_uv, (uv.y - u_heat[hi].y) / (r_uv * 2.1));
        if (dxy.y > -0.25 && dxy.y < 1.35 && abs(dxy.x) < 1.15) {
            float plume = exp(-dxy.x * dxy.x * 2.6)
                        * smoothstep(-0.25, 0.20, dxy.y)
                        * (1.0 - smoothstep(0.45, 1.35, dxy.y));
            if (plume > 0.01) {
                float pd = texture(u_pdepth, min(sharp_uv(uv) * u_uv_scale, uv_max)).r;
                if (pd >= u_heat[hi].w - 0.85) {
                    float w1 = sin(uv.y * 62.0 - t_fx * 9.5 + uv.x * 16.0);
                    float w2 = cos(uv.x * 48.0 - t_fx * 7.1 - uv.y * 22.0);
                    sample_uv += vec2(w1, w2 * 0.5) * (plume * u_heat_str[hi] * 0.0042);
                }
            }
        }
    }

    // Subtle lens raindrop streaks around outer screen edges (center reticle always clear)
    float rain_glint = 0.0;
    if (u_cam_fx.x > 0.01) {
        float edge_m = smoothstep(0.32, 0.88, length((uv - 0.5) * vec2(1.12, 1.0)));
        if (edge_m > 0.01) {
            vec3 d1 = rain_lens_layer(uv, t_fx, vec2(11.0, 6.0));
            vec3 d2 = rain_lens_layer(uv + vec2(0.37, 0.19), t_fx * 1.25, vec2(19.0, 10.0));
            sample_uv += (d1.xy + d2.xy * 0.65) * (edge_m * u_cam_fx.x);
            rain_glint = (d1.z + d2.z * 0.65) * (edge_m * u_cam_fx.x);
        }
    }
    sample_uv = clamp(sample_uv, vec2(0.0), vec2(1.0));

    vec2 suv = min(sharp_uv(sample_uv) * u_uv_scale, uv_max);
    vec4 base = texture(u_hdr, suv);
    vec3 col = u_aa_on ? edge_aware_fxaa(suv, uv_max, base.rgb) : base.rgb;

    // Film lens (negative focus): true shallow focus over the whole frame, |u_dof_focus| metres away.
    if (u_cam_fx.w > 0.01 && u_dof_focus < -0.05) {
        float f = -u_dof_focus;
        float d0 = texture(u_pdepth, suv).r;
        float rmax = max(1.0, u_src_size.y * 0.030 * u_cam_fx.w);     // blur circle in source pixels
        float lens = max(1.0, f * 0.14);                              // far subjects are shot on long lenses
        float c0 = rmax * min(1.0, lens * abs(d0 - f) / max(d0, 0.05));
        vec2 rpx = u_uv_scale / max(u_src_size, vec2(1.0));
        vec3 acc = col;
        float wsum = 1.0;
        for (int i = 0; i < 28; i++) {
            float rr = sqrt((float(i) + 0.5) / 28.0) * rmax;
            float an = float(i) * 2.3999632;
            vec2 tuv = clamp(suv + vec2(cos(an), sin(an)) * rr * rpx, vec2(0.0), uv_max);
            float dt = texture(u_pdepth, tuv).r;
            float ct = rmax * min(1.0, lens * abs(dt - f) / max(dt, 0.05));
            if (dt > d0) ct = min(ct, c0);                            // what is behind never smears over what is sharp
            float w = smoothstep(rr - 1.0, rr + 1.0, ct);
            acc += texture(u_hdr, tuv).rgb * w;
            wsum += w;
        }
        col = acc / wsum;
    }
    // Subtle peripheral ADS / cutscene Depth-of-Field (reticle & focus plane always crisp)
    else if (u_cam_fx.w > 0.01) {
        float rad_m = smoothstep(0.22, 0.76, length(uv - 0.5));
        if (rad_m > 0.01) {
            float d_cur = texture(u_pdepth, suv).r;
            float d_foc = (u_dof_focus > 0.05)
                ? u_dof_focus
                : texture(u_pdepth, min(vec2(0.5) * u_uv_scale, uv_max)).r;
            if (d_foc < 850.0) {
                float coc = clamp(abs(min(d_cur, 120.0) - min(d_foc, 120.0)) / max(3.5, d_foc * 0.85), 0.0, 1.0);
                float blur_k = coc * rad_m * u_cam_fx.w;
                if (blur_k > 0.02) {
                    vec2 rpx = (u_uv_scale / max(u_src_size, vec2(1.0))) * (blur_k * 2.6);
                    vec3 acc = col;
                    acc += texture(u_hdr, clamp(suv + vec2( rpx.x,  rpx.y * 0.5), vec2(0.0), uv_max)).rgb;
                    acc += texture(u_hdr, clamp(suv + vec2(-rpx.x, -rpx.y * 0.5), vec2(0.0), uv_max)).rgb;
                    acc += texture(u_hdr, clamp(suv + vec2(-rpx.x * 0.5,  rpx.y), vec2(0.0), uv_max)).rgb;
                    acc += texture(u_hdr, clamp(suv + vec2( rpx.x * 0.5, -rpx.y), vec2(0.0), uv_max)).rgb;
                    col = mix(col, acc * 0.2, clamp(blur_k * 0.85, 0.0, 0.72));
                }
            }
        }
    }

    if (rain_glint > 0.005) {
        col += vec3(0.42, 0.52, 0.68) * (rain_glint * 0.32);
    }

    if (u_bloom > 0.001) {
        vec3 b = texture(u_b0, sample_uv).rgb * 0.50;
        if (u_bloom_levels >= 2) b += texture(u_b1, sample_uv).rgb * 0.35;
        if (u_bloom_levels >= 3) b += texture(u_b2, sample_uv).rgb * 0.25;
        col += b * u_bloom;
    }

    if (u_rolloff > 1.5) {
        col = agx_shoulder(col);
    } else if (u_rolloff > 0.5) {
        vec3 ex = max(col - 0.94, vec3(0.0));
        col = min(col, vec3(0.94)) + ex / (1.0 + ex * 1.6);
    }
    col = clamp(col, 0.0, 1.0);

    if (u_lm_on) {
        vec3 lm = clamp(texture(u_lm, uv).rgb, 0.0, u_look > 0.5 ? 8.0 : 1.0);
        vec3 gb = texture(u_gbloom, uv).rgb;
        if (u_char_lift > 0.01) {
            float mat = texture(u_aux, suv).a;
            if (mat > 0.65 && mat < 0.85) {
                float lit = max(lm.r, max(lm.g, lm.b));
                // The look lifts figures in the dark only and eases them down under a lamp, so faces keep detail.
                lm = u_look > 0.5 ? lm * mix(1.0 + u_char_lift, min(1.0, 1.05 / max(lit, 0.01)), smoothstep(0.55, 1.15, lit))
                                  : min(vec3(1.0), lm * (1.0 + u_char_lift));
            }
        }
        if (u_look > 0.5) {               // lamps may brighten; highlights roll off instead of clipping
            // What is already bright (flames, sparks, bulbs) keeps its colour: lamps lift only what is dim.
            lm = mix(lm, min(lm, vec3(1.0)), smoothstep(0.60, 0.95, max(col.r, max(col.g, col.b))));
            float over = smoothstep(1.0, 1.3, max(lm.r, max(lm.g, lm.b)));
            col = col * lm + gb + u_lift;
            vec3 ov = max(col - 0.72, vec3(0.0));
            col = mix(clamp(col, 0.0, 1.0), clamp(min(col, vec3(0.72)) + ov / (1.0 + ov * 2.6), 0.0, 1.0), over);
        } else {
            col = clamp(col * lm + gb + u_lift, 0.0, 1.0);
        }
    }

    if (u_edge > 0.001) {
        float emat = texture(u_aux, suv).a;
        if (emat > 0.65 && emat < 0.85) {
            // Light from above and the left only, fading over 3 px: a rim on all sides reads as ink.
            vec2 px = u_uv_scale / max(u_src_size, vec2(1.0));
            float d0 = texture(u_pdepth, suv).r;
            float gap = 0.22 + d0 * 0.012, e = 0.0;
            for (int i = 1; i <= 3; i++) {
                float f = 1.0 - float(i - 1) * 0.36;
                e = max(e, 0.80 * f * step(gap, texture(u_pdepth, clamp(suv + vec2(0.0, px.y * float(i)), vec2(0.0), uv_max)).r - d0));
                e = max(e, 0.62 * f * step(gap, texture(u_pdepth, clamp(suv + vec2(-px.x * float(i), px.y), vec2(0.0), uv_max)).r - d0)
                             * step(gap, texture(u_pdepth, clamp(suv + vec2(-px.x * float(i), 0.0), vec2(0.0), uv_max)).r - d0));
            }
            if (e > 0.0) {
                e *= min(0.90, 0.45 + 1.4 * dot(base.rgb, vec3(0.333)));     // follows the surface under it
                vec3 ec = vec3(0.30, 0.39, 0.54);
                if (u_lm_on) {
                    vec3 l = texture(u_lm, uv).rgb;
                    ec = mix(ec, vec3(0.72, 0.50, 0.27), clamp((max(l.r, l.g) - l.b) * 1.6, 0.0, 1.0));
                }
                col = clamp(col + ec * e * u_edge, 0.0, 1.0);
            }
        }
    }

    if (abs(u_gamma - 1.0) > 0.001) {
        col = pow(col, vec3(u_gamma));
    }

    if (u_lut_on) {
        col = vec3(
            texture(u_lut, vec2((col.r * 255.0 + 0.5) / 256.0, 0.5)).r,
            texture(u_lut, vec2((col.g * 255.0 + 0.5) / 256.0, 0.5)).g,
            texture(u_lut, vec2((col.b * 255.0 + 0.5) / 256.0, 0.5)).b
        );
    }

    if (u_lut3d_on) {
        col = sample_lut3d(col);
    }

    if (u_desat > 0.005) {
        float luma = dot(col, vec3(0.299, 0.587, 0.114));
        col = mix(col, vec3(luma), u_desat);
    }

    // Subtle crystalline frost rim around outer viewport edges in winter storms
    if (u_cam_fx.y > 0.01) {
        float ed = smoothstep(0.56, 1.18, length((uv - 0.5) * 2.0));
        if (ed > 0.01) {
            float cr = vnoise2f(uv * 28.0) * 0.65 + vnoise2f(uv * 72.0 + 4.3) * 0.35;
            float frost_a = ed * smoothstep(0.28, 0.82, cr) * u_cam_fx.y * 0.34;
            col = mix(col, vec3(0.76, 0.86, 0.96), clamp(frost_a, 0.0, 0.40));
        }
    }

    if (u_vignette > 0.005) {
        vec2 r = (uv - 0.5) * 2.0;
        if (u_vig_mode == 2) {
            float v = max(0.0, 1.0 - u_vignette * pow(0.55 * r.x * r.x + 0.45 * r.y * r.y, 1.2));
            col *= v;
        } else {
            float d = length(r);
            float a = clamp((d - 0.62) / 0.55, 0.0, 1.0);
            col *= (1.0 - a * a * u_vignette);
        }
    }

    if (u_grain > 0.005) {
        vec2 cell = floor(fc * 0.5);
        float rnd = hash12(cell + vec2(u_grain_seed, u_grain_seed * 0.37));
        float delta = (rnd < 0.333 ? -1.0 : (rnd > 0.666 ? 1.0 : 0.0)) * (28.0 / 255.0) * u_grain;
        col = clamp(col + delta, 0.0, 1.0);
    }

    if (u_scanlines > 0.005) {
        if ((int(fc.y) & 1) == 1) col *= (1.0 - u_scanlines);
    }

    if (u_dither_step > 0.5) {
        ivec2 p = ivec2(fc) & 3;
        float off = (BAYER[p.y * 4 + p.x] + 0.5) / 16.0 - 0.5;
        vec3 q = floor((col * 255.0 + off * u_dither_step) / u_dither_step + 0.5) * u_dither_step;
        col = clamp(q / 255.0, 0.0, 1.0);
    }

    // X byte 0 = what the old frombytes+blit left; M6 compares whole packed pixels
    f_color = (u_rb == 1)
        ? vec4(col.bgr, 0.0)
        : ((u_rb == 2) ? vec4(col.rgb, 0.0) : vec4(col, u_alpha ? base.a : 1.0));
}
"""

_PDEPTH8_FRAG = """#version 330
in vec2 v_uv;
uniform sampler2D u_pdepth;
uniform vec2 u_uv_scale;
out vec4 f_color;
void main() {
    float d = texture(u_pdepth, v_uv * u_uv_scale).r;
    float b = clamp(floor(d * (255.0 / 64.0) + 0.5), 0.0, 254.0) / 255.0;
    f_color = vec4(b, 0.0, 0.0, 1.0);
}
"""

_DEPTH_PACK_FRAG = """#version 330
in vec2 v_uv;
uniform sampler2D u_depth;
uniform vec2 u_uv_scale;
out vec4 f_color;
void main() {
    float v = clamp(texture(u_depth, v_uv * u_uv_scale).r, 0.0, 0.9999999);
    float r = floor(v * 255.0);
    float rem1 = v * 255.0 - r;
    float g = floor(rem1 * 255.0);
    float rem2 = rem1 * 255.0 - g;
    float b = floor(rem2 * 255.0 + 0.5);
    f_color = vec4(r / 255.0, g / 255.0, min(255.0, b) / 255.0, 1.0);
}
"""

_QUAD = np.array((-1.0, -1.0, 1.0, -1.0, -1.0, 1.0, 1.0, 1.0), dtype=np.float32)
_CORNERS = np.array(((-1.0, -1.0), (1.0, -1.0), (-1.0, 1.0),
                     (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)), dtype=np.float32)


def _raw_bgrx(s):
    """True when the surface's bytes are tight top-down BGRX (no per-pixel alpha)."""
    return (s.get_bitsize() == 32 and not s.get_flags() & pygame.SRCALPHA
            and s.get_pitch() == s.get_width() * 4
            and s.get_masks()[:3] == (0xFF0000, 0xFF00, 0xFF))


def _raw_rgbx(s):
    """True when the surface's bytes are tight top-down RGBX (common on Android SDL2)."""
    return (s.get_bitsize() == 32 and not s.get_flags() & pygame.SRCALPHA
            and s.get_pitch() == s.get_width() * 4
            and s.get_masks()[:3] == (0xFF, 0xFF00, 0xFF0000))


def _quality():
    try:
        from core.user_settings import SETTINGS
        return int(SETTINGS.quality_3d)
    except Exception:
        return 2


def _flash_scale():
    try:
        from core.user_settings import SETTINGS
        return 0.35 if SETTINGS.flash_reduction else 1.0
    except Exception:
        return 1.0


def _film_grain_on():
    try:
        from core.user_settings import SETTINGS
        return bool(SETTINGS.film_grain)
    except Exception:
        return True


def _gfx_flag(name, default=True):
    try:
        from core.user_settings import SETTINGS
        return bool(getattr(SETTINGS, name, default))
    except Exception:
        return default


def _reduced_motion():
    try:
        from core.user_settings import SETTINGS
        return bool(SETTINGS.reduced_motion)
    except Exception:
        return False


class PostPipeline:
    """GPU HDR bloom, 2.5D lightmap, LUT grading, dither and crisp upscale."""

    def __init__(self, ctx, mobile_fast=False):
        self.ctx = ctx
        self._mobile_fast = bool(mobile_fast)
        from .gles import compile_program as _compile_program, gles_caps as _gles_caps
        caps = _gles_caps(ctx)
        if self._mobile_fast:
            self._color_dtype = caps.get("mobile_color_dtype", "f1")
            self._has_pdepth = caps.get("mobile_pdepth_spec") is not None
            self._clear_prog = _compile_program(
                ctx, vertex_shader=_FULL_VERT, fragment_shader=_MRT_CLEAR_MOBILE_FRAG,
            )
            self._dclear_prog = _compile_program(
                ctx, vertex_shader=_FULL_VERT, fragment_shader=_DEPTH_CLEAR_FRAG,
            )
            self._bg_prog = _compile_program(
                ctx, vertex_shader=_FULL_VERT, fragment_shader=_BG_UPLOAD_MOBILE_FRAG,
            )
            self._lm_prog = _compile_program(
                ctx, vertex_shader=_LM_QUAD_VERT, fragment_shader=_LM_QUAD_FRAG,
                mobile_mediump=True,
            )
            self._final_prog = _compile_program(
                ctx, vertex_shader=_FULL_VERT, fragment_shader=_FINAL_MOBILE_FRAG,
                mobile_mediump=True,
            )
            self._bright_prog = self._blur_prog = None
            self._ssao_prog = self._ssao_blur_prog = None
            self._vol_prog = self._vol_blur_prog = self._atmos_prog = None
        else:
            self._color_dtype = caps["color_dtype"]
            self._has_pdepth = caps["pdepth_spec"] is not None
            self._clear_prog = _compile_program(ctx, vertex_shader=_FULL_VERT, fragment_shader=_MRT_CLEAR_FRAG)
            self._dclear_prog = _compile_program(ctx, vertex_shader=_FULL_VERT, fragment_shader=_DEPTH_CLEAR_FRAG)
            self._bg_prog = _compile_program(ctx, vertex_shader=_FULL_VERT, fragment_shader=_BG_UPLOAD_FRAG)
            self._bright_prog = _compile_program(ctx, vertex_shader=_FULL_VERT, fragment_shader=_BRIGHT_FRAG)
            self._blur_prog = _compile_program(ctx, vertex_shader=_FULL_VERT, fragment_shader=_BLUR_FRAG)
            self._lm_prog = _compile_program(ctx, vertex_shader=_LM_QUAD_VERT, fragment_shader=_LM_QUAD_FRAG)
            self._ssao_prog = _compile_program(ctx, vertex_shader=_FULL_VERT, fragment_shader=_SSAO_FRAG)
            self._ssao_blur_prog = _compile_program(ctx, vertex_shader=_FULL_VERT, fragment_shader=_SSAO_BLUR_FRAG)
            self._vol_prog = _compile_program(ctx, vertex_shader=_FULL_VERT, fragment_shader=_VOL_FRAG)
            self._vol_blur_prog = _compile_program(ctx, vertex_shader=_FULL_VERT, fragment_shader=_VOL_BLUR_FRAG)
            self._atmos_prog = _compile_program(ctx, vertex_shader=_FULL_VERT, fragment_shader=_ATMOS_FRAG)
            self._final_prog = _compile_program(ctx, vertex_shader=_FULL_VERT, fragment_shader=_FINAL_FRAG)

        self._quad_vbo = ctx.buffer(_QUAD.tobytes())
        self._clear_vao = ctx.vertex_array(self._clear_prog, [(self._quad_vbo, "2f", "in_pos")])
        self._dclear_vao = ctx.vertex_array(self._dclear_prog, [(self._quad_vbo, "2f", "in_pos")])
        self._bg_vao = ctx.vertex_array(self._bg_prog, [(self._quad_vbo, "2f", "in_pos")])
        self._final_vao = ctx.vertex_array(self._final_prog, [(self._quad_vbo, "2f", "in_pos")])
        if self._mobile_fast:
            self._bright_vao = self._blur_vao = None
            self._ssao_vao = self._ssao_blur_vao = None
            self._vol_vao = self._vol_blur_vao = self._atmos_vao = None
        else:
            self._bright_vao = ctx.vertex_array(self._bright_prog, [(self._quad_vbo, "2f", "in_pos")])
            self._blur_vao = ctx.vertex_array(self._blur_prog, [(self._quad_vbo, "2f", "in_pos")])
            self._ssao_vao = ctx.vertex_array(self._ssao_prog, [(self._quad_vbo, "2f", "in_pos")])
            self._ssao_blur_vao = ctx.vertex_array(self._ssao_blur_prog, [(self._quad_vbo, "2f", "in_pos")])
            self._vol_vao = ctx.vertex_array(self._vol_prog, [(self._quad_vbo, "2f", "in_pos")])
            self._vol_blur_vao = ctx.vertex_array(self._vol_blur_prog, [(self._quad_vbo, "2f", "in_pos")])
            self._atmos_vao = ctx.vertex_array(self._atmos_prog, [(self._quad_vbo, "2f", "in_pos")])
        try:
            ctx.depth_func = "1"
            self._depth_always = "1"
        except Exception:
            self._depth_always = ">="
        ctx.depth_func = "<"

        self._lm_vbo = ctx.buffer(reserve=1 << 16, dynamic=True)
        self._lm_vao = ctx.vertex_array(
            self._lm_prog, [(self._lm_vbo, "2f 4f 4f 4f", "in_corner", "in_rect", "in_col", "in_cone")]
        )

        self._bloom_size = None
        self._bloom_lvls = []
        self._present_size = None
        self._present_tex = None
        self._present_fbo = None
        self._mob_surf = None
        self._mob_surf_key = None
        self._pbos = None
        self._pbo_key = None
        self._pbo_idx = 0
        self._pbo_primed = False
        self._pbo_ok = bool(caps.get("pbo_ok", True))
        self._lm_size = None
        self._lm_tex = self._lm_fbo = None
        self._gb_tex = self._gb_fbo = None
        self._bg_size = None
        self._bg_tex = None
        self._luts = OrderedDict()
        self._dummy_tex = ctx.texture((1, 1), 4, b"\x00\x00\x00\xff")
        self._white_tex = ctx.texture((1, 1), 4, b"\xff\xff\xff\xff")
        self._atmos_sig = None
        self._ssao_tex = self._ssao_fbo = None
        self._ssao_blur_tex = self._ssao_blur_fbo = None
        self._vol_tex = self._vol_fbo = None
        self._vol_blur_tex = self._vol_blur_fbo = None
        self._atmos_tex = self._atmos_fbo = None
        self._aux_tex = None
        self._pdepth_tex = None
        self._cover_prog = self._cover_vao = self._cover_fbo = self._cover_key = None
        self._pdepth8_prog = None
        self._pdepth8_vao = None
        self._depth_pack_prog = None
        self._depth_pack_vao = None

    def clear_mrt(self, mrt_fbo, col4):
        import moderngl
        ctx = self.ctx
        mrt_fbo.use()
        ctx.color_mask = (True, True, True, True)
        ctx.disable(moderngl.DEPTH_TEST | moderngl.BLEND | moderngl.CULL_FACE)
        self._clear_prog["u_color"].value = tuple(float(x) for x in col4)
        self._clear_vao.render(moderngl.TRIANGLE_STRIP)
        self.clear_depth(mrt_fbo)

    def cover_aux(self, aux_tex, depth_tex, size):
        """Mark every pixel the first-person overlay covers as plain surface, so
        figure effects (edge light, lift) do not shine through the held gun."""
        import moderngl
        ctx = self.ctx
        if self._cover_prog is None:
            from .gles import compile_program as _compile_program
            self._cover_prog = _compile_program(ctx, vertex_shader=_COVER_VERT, fragment_shader=_COVER_FRAG)
            self._cover_vao = ctx.vertex_array(self._cover_prog, [(self._quad_vbo, "2f", "in_pos")])
        if self._cover_key is not aux_tex:
            if self._cover_fbo is not None:
                self._cover_fbo.release()
            self._cover_fbo = ctx.framebuffer(color_attachments=[aux_tex], depth_attachment=depth_tex)
            self._cover_key = aux_tex
        self._cover_fbo.use()
        ctx.viewport = (0, 0) + tuple(size)
        ctx.color_mask = (True, True, True, True)
        ctx.depth_mask = False
        ctx.enable(moderngl.DEPTH_TEST)
        ctx.disable(moderngl.BLEND | moderngl.CULL_FACE)
        ctx.depth_func = ">"          # quad at the far plane: passes only where the overlay wrote depth
        self._cover_vao.render(moderngl.TRIANGLE_STRIP)
        ctx.depth_func = "<"
        ctx.depth_mask = True

    def clear_depth(self, fbo):
        import moderngl
        ctx = self.ctx
        fbo.use()
        ctx.color_mask = (False, False, False, False)
        ctx.depth_mask = True
        ctx.enable(moderngl.DEPTH_TEST)
        ctx.depth_func = self._depth_always
        ctx.disable(moderngl.BLEND | moderngl.CULL_FACE)
        self._dclear_vao.render(moderngl.TRIANGLE_STRIP)
        ctx.color_mask = (True, True, True, True)
        ctx.depth_func = "<"

    def upload_bg(self, mrt_fbo, surface):
        import moderngl
        ctx = self.ctx
        w, h = surface.get_size()
        if self._bg_size != (w, h):
            if self._bg_tex is not None:
                self._bg_tex.release()
            self._bg_tex = ctx.texture((w, h), 4)
            self._bg_tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
            self._bg_size = (w, h)
        raw = _raw_bgrx(surface)
        if raw:
            self._bg_tex.write(surface.get_view("1"))
        else:
            self._bg_tex.write(pygame.image.tobytes(surface, "RGBA", True))
        mrt_fbo.use()
        ctx.viewport = (0, 0, w, h)
        ctx.color_mask = (True, True, True, True)
        self._bg_tex.use(location=1)
        self._bg_prog["u_bg"].value = 1
        self._bg_prog["u_raw"].value = raw
        ctx.disable(moderngl.DEPTH_TEST | moderngl.BLEND | moderngl.CULL_FACE)
        self._bg_vao.render(moderngl.TRIANGLE_STRIP)
        self.clear_depth(mrt_fbo)

    def _ensure_bloom(self, w, h):
        if self._bloom_size == (w, h) and self._bloom_lvls:
            return
        import moderngl
        self._drop_bloom()
        ctx = self.ctx
        lvls = []
        lw, lh = max(8, w // 2), max(8, h // 2)
        for _ in range(3):
            ta = ctx.texture((lw, lh), 4, dtype=self._color_dtype)
            tb = ctx.texture((lw, lh), 4, dtype=self._color_dtype)
            for t in (ta, tb):
                t.filter = (moderngl.LINEAR, moderngl.LINEAR)
                t.repeat_x = t.repeat_y = False
            fa = ctx.framebuffer(color_attachments=[ta])
            fb = ctx.framebuffer(color_attachments=[tb])
            lvls.append((lw, lh, ta, fa, tb, fb))
            lw, lh = max(4, lw // 2), max(4, lh // 2)
        self._bloom_lvls = lvls
        self._bloom_size = (w, h)

    def _drop_bloom(self):
        for _lw, _lh, ta, fa, tb, fb in self._bloom_lvls:
            for o in (fa, fb, ta, tb):
                try:
                    o.release()
                except Exception:
                    pass
        self._bloom_lvls = []
        self._bloom_size = None

    def _drop_atmos(self):
        for o in (self._ssao_fbo, self._ssao_tex, self._ssao_blur_fbo,
                  self._ssao_blur_tex, self._vol_fbo, self._vol_tex,
                  self._vol_blur_fbo, self._vol_blur_tex,
                  self._atmos_fbo, self._atmos_tex):
            if o is not None:
                try:
                    o.release()
                except Exception:
                    pass
        self._ssao_tex = self._ssao_fbo = None
        self._ssao_blur_tex = self._ssao_blur_fbo = None
        self._vol_tex = self._vol_fbo = None
        self._vol_blur_tex = self._vol_blur_fbo = None
        self._atmos_tex = self._atmos_fbo = None
        self._atmos_sig = None

    def _ensure_atmos(self, w, h, depth_tex):
        sig = (w, h, id(depth_tex))
        if self._atmos_sig == sig and self._atmos_fbo is not None:
            return
        import moderngl
        self._drop_atmos()
        ctx = self.ctx
        hw, hh = max(8, w // 2), max(8, h // 2)
        self._ssao_tex = ctx.texture((hw, hh), 4)
        self._ssao_blur_tex = ctx.texture((hw, hh), 4)
        self._vol_tex = ctx.texture((hw, hh), 4, dtype=self._color_dtype)
        self._vol_blur_tex = ctx.texture((hw, hh), 4, dtype=self._color_dtype)
        for t in (self._ssao_tex, self._ssao_blur_tex, self._vol_tex, self._vol_blur_tex):
            t.filter = (moderngl.LINEAR, moderngl.LINEAR)
            t.repeat_x = t.repeat_y = False
        self._ssao_fbo = ctx.framebuffer(color_attachments=[self._ssao_tex])
        self._ssao_blur_fbo = ctx.framebuffer(color_attachments=[self._ssao_blur_tex])
        self._vol_fbo = ctx.framebuffer(color_attachments=[self._vol_tex])
        self._vol_blur_fbo = ctx.framebuffer(color_attachments=[self._vol_blur_tex])
        self._atmos_tex = ctx.texture((w, h), 4, dtype=self._color_dtype)
        self._atmos_tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self._atmos_tex.repeat_x = self._atmos_tex.repeat_y = False
        self._atmos_fbo = ctx.framebuffer(color_attachments=[self._atmos_tex],
                                          depth_attachment=depth_tex)
        self._atmos_sig = sig

    def apply_atmos(self, r, n_pl=0):
        """Run half-res SSAO + volumetric beams + wet reflections + height fog into ``_atmos_fbo``.
        Returns True when ``_atmos_tex`` / ``_atmos_fbo`` is populated."""
        if not self._has_pdepth or getattr(r, "_mobile_fast", False):
            return False
        q = min(_quality(), int(getattr(r, "post_quality_cap", 3)))
        if q <= 0:
            return False
        upgrade_on = os.environ.get("ACA_SHADER_UPGRADE", "1").strip().lower() not in ("0", "false", "off")
        ssao_taps = min(12 if q >= 2 else 6, int(getattr(r, "ssao_taps_cap", 12)))
        ssao_on = bool(getattr(r, "ssao", True)) and ssao_taps > 0
        wet = float(getattr(r, "wetness", 0.0))
        marble = float(getattr(r, "marble_refl", 0.0))
        hf = getattr(r, "height_fog", None)
        vol_dens = float(getattr(r, "volumetrics", 0.0))
        sun_vol = float(getattr(r, "sun_volumetrics", 0.0))
        vol_steps = min(16 if q >= 3 else (12 if q >= 2 else 0), int(getattr(r, "vol_cap", 16)))
        spot_active = getattr(r, "_spot_active", ())
        vol_on = (upgrade_on and _gfx_flag("gfx_volumetrics", True) and vol_steps > 0
                  and ((vol_dens > 0.005 and len(spot_active) > 0)
                       or (sun_vol > 0.005 and getattr(r, "_sun", None) is not None)))
        if not ssao_on and wet <= 0.01 and marble <= 0.01 and not hf and not vol_on:
            return False
        import moderngl
        ctx = self.ctx
        tex_w = int(getattr(r, "_tex_w", r.w))
        tex_h = int(getattr(r, "_tex_h", r.h))
        uv_scale = getattr(r, "_uv_scale", (1.0, 1.0))
        self._ensure_atmos(tex_w, tex_h, r._depth)
        ctx.color_mask = (True, True, True, True)
        ctx.disable(moderngl.DEPTH_TEST | moderngl.BLEND | moderngl.CULL_FACE)
        hw_a, hh_a = max(1, r.w // 2), max(1, r.h // 2)
        tx_half = 1.0 / max(1, tex_w // 2)
        ty_half = 1.0 / max(1, tex_h // 2)

        if ssao_on:
            self._ssao_fbo.use()
            ctx.viewport = (0, 0, hw_a, hh_a)
            r._pdepth.use(location=0)
            r._aux.use(location=1)
            sp = self._ssao_prog
            sp["u_pdepth"].value = 0
            sp["u_aux"].value = 1
            sp["u_uv_scale"].value = uv_scale
            sp["u_focal"].value = float(r.focal)
            sp["u_hw"].value = float(r.w * 0.5)
            sp["u_hh"].value = float(r.h * 0.5)
            sp["u_taps"].value = ssao_taps
            self._ssao_vao.render(moderngl.TRIANGLE_STRIP)

            # Separable 2-pass cross-bilateral blur (H -> _ssao_blur_tex, V -> _ssao_tex)
            bp = self._ssao_blur_prog
            r._pdepth.use(location=1)
            r._aux.use(location=2)
            bp["u_ssao"].value = 0
            bp["u_pdepth"].value = 1
            bp["u_aux"].value = 2
            bp["u_uv_scale"].value = uv_scale

            self._ssao_blur_fbo.use()
            ctx.viewport = (0, 0, hw_a, hh_a)
            self._ssao_tex.use(location=0)
            bp["u_step"].value = (tx_half, 0.0)
            self._ssao_blur_vao.render(moderngl.TRIANGLE_STRIP)

            self._ssao_fbo.use()
            ctx.viewport = (0, 0, hw_a, hh_a)
            self._ssao_blur_tex.use(location=0)
            bp["u_step"].value = (0.0, ty_half)
            self._ssao_blur_vao.render(moderngl.TRIANGLE_STRIP)
            self._ssao_tex.use(location=3)
        else:
            self._white_tex.use(location=3)

        if vol_on:
            self._vol_fbo.use()
            ctx.viewport = (0, 0, hw_a, hh_a)
            r._pdepth.use(location=0)
            r._spot_tex[0].use(location=1)
            r._spot_tex[1].use(location=2)
            r._sh_tex.use(location=3)
            vp = self._vol_prog
            vp["u_pdepth"].value = 0
            vp["u_spot_tex0"].value = 1
            vp["u_spot_tex1"].value = 2
            vp["u_sh_tex"].value = 3
            vp["u_uv_scale"].value = uv_scale
            vp["u_cam"].value = tuple(r.cam)
            vp["u_right"].value = tuple(r.right)
            vp["u_up"].value = tuple(r.up)
            vp["u_fwd"].value = tuple(r.fwd)
            vp["u_focal"].value = float(r.focal)
            vp["u_hw"].value = float(r.w * 0.5)
            vp["u_hh"].value = float(r.h * 0.5)
            vp["u_steps"].value = int(vol_steps)
            vp["u_spot_n"].value = min(2, len(spot_active))
            su = getattr(r, "_spot_uniforms", None) or {}
            vp["u_spot_cam"].value = su.get("u_spot_cam", [(0.0, 0.0, 0.0), (0.0, 0.0, 0.0)])
            vp["u_spot_right"].value = su.get("u_spot_right", [(1.0, 0.0, 0.0), (1.0, 0.0, 0.0)])
            vp["u_spot_up"].value = su.get("u_spot_up", [(0.0, 1.0, 0.0), (0.0, 1.0, 0.0)])
            vp["u_spot_fwd"].value = su.get("u_spot_fwd", [(0.0, 0.0, 1.0), (0.0, 0.0, 1.0)])
            vp["u_spot_tan"].value = su.get("u_spot_tan", [1.0, 1.0])
            vp["u_spot_near"].value = su.get("u_spot_near", [0.25, 0.25])
            vp["u_spot_far"].value = su.get("u_spot_far", [10.0, 10.0])
            scols = [(0.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 0.0)]
            scones = [0.7, 0.7]
            for s_i, (_idx, L) in enumerate(spot_active[:2]):
                lc = L.get("color", (255, 220, 180))
                scols[s_i] = (lc[0] / 255.0, lc[1] / 255.0, lc[2] / 255.0, float(L.get("intensity", 1.0)))
                scones[s_i] = float(L.get("cone", 0.7))
            vp["u_spot_col"].value = scols
            vp["u_spot_cone"].value = scones
            vp["u_vol_dens"].value = vol_dens
            vp["u_sun_vol"].value = sun_vol
            sun = getattr(r, "_sun", None)
            vp["u_sh_on"].value = sun is not None
            if sun is not None:
                vp["u_sh_cam"].value = sun["u_sh_cam"]
                vp["u_sh_right"].value = sun["u_sh_right"]
                vp["u_sh_up"].value = sun["u_sh_up"]
                vp["u_sh_fwd"].value = sun["u_sh_fwd"]
                vp["u_sh_half"].value = sun["u_sh_half"]
                vp["u_sh_far"].value = sun["u_sh_far"]
            else:
                vp["u_sh_cam"].value = (0.0, 0.0, 0.0)
                vp["u_sh_right"].value = (1.0, 0.0, 0.0)
                vp["u_sh_up"].value = (0.0, 1.0, 0.0)
                vp["u_sh_fwd"].value = (0.0, -1.0, 0.0)
                vp["u_sh_half"].value = 10.0
                vp["u_sh_far"].value = 80.0
            lt = getattr(getattr(r, "light", None), "tint", (0.85, 0.90, 1.0))
            vp["u_sun_col"].value = tuple(float(x) for x in lt)
            self._vol_vao.render(moderngl.TRIANGLE_STRIP)

            self._vol_blur_fbo.use()
            ctx.viewport = (0, 0, hw_a, hh_a)
            self._vol_tex.use(location=0)
            r._pdepth.use(location=1)
            vbp = self._vol_blur_prog
            vbp["u_vol"].value = 0
            vbp["u_pdepth"].value = 1
            vbp["u_texel"].value = (tx_half, ty_half)
            vbp["u_uv_scale"].value = uv_scale
            self._vol_blur_vao.render(moderngl.TRIANGLE_STRIP)
            self._vol_blur_tex.use(location=5)
            # Re-bind SSAO on unit 3 (clobbered by r._sh_tex during vol pass)
            (self._ssao_tex if ssao_on else self._white_tex).use(location=3)
        else:
            self._dummy_tex.use(location=5)

        self._atmos_fbo.use()
        ctx.viewport = (0, 0, r.w, r.h)
        r._color.use(location=0)
        r._aux.use(location=1)
        r._pdepth.use(location=2)
        r._pl_tex.use(location=4)
        ap = self._atmos_prog
        ap["u_hdr"].value = 0
        ap["u_aux"].value = 1
        ap["u_pdepth"].value = 2
        ap["u_ssao"].value = 3
        ap["u_pl_tex"].value = 4
        ap["u_vol"].value = 5
        ap["u_vol_on"].value = vol_on
        ap["u_upgrade"].value = upgrade_on
        ap["u_uv_scale"].value = uv_scale
        ap["u_cam"].value = tuple(r.cam)
        ap["u_right"].value = tuple(r.right)
        ap["u_up"].value = tuple(r.up)
        ap["u_fwd"].value = tuple(r.fwd)
        ap["u_focal"].value = float(r.focal)
        ap["u_hw"].value = float(r.w * 0.5)
        ap["u_hh"].value = float(r.h * 0.5)
        ap["u_ssao_str"].value = 0.52 if ssao_on else 0.0
        ap["u_wet"].value = wet
        ap["u_marble"].value = marble
        ap["u_rain_ripples"].value = float(getattr(r, "rain_ripples", 0.0))
        try:
            from engine.core import now_s
            ap["u_time"].value = float(now_s())
        except Exception:
            ap["u_time"].value = 0.0
        ssr_allowed = _gfx_flag("gfx_ssr", True)
        ap["u_ssr_steps"].value = min(12 if (q >= 2 and ssr_allowed) else 0, int(getattr(r, "ssr_cap", 12)))
        ap["u_pl_n"].value = int(n_pl)
        fog = getattr(r, "fog", (18, 22, 34))
        ap["u_sky_col"].value = (fog[0] / 255.0, fog[1] / 255.0, fog[2] / 255.0)
        if hf:
            dens, base_y, falloff, hcol = hf
            ap["u_hf_params"].value = (float(dens), float(base_y), float(falloff), 0.72)
            ap["u_hf_col"].value = (hcol[0] / 255.0, hcol[1] / 255.0, hcol[2] / 255.0)
        else:
            ap["u_hf_params"].value = (0.0, 0.0, 1.0, 0.0)
            ap["u_hf_col"].value = (0.0, 0.0, 0.0)
        self._atmos_vao.render(moderngl.TRIANGLE_STRIP)
        return True

    def _ensure_present(self, w, h):
        if self._present_size == (w, h) and self._present_fbo is not None:
            return
        import moderngl
        for o in (self._present_fbo, self._present_tex):
            if o is not None:
                try:
                    o.release()
                except Exception:
                    pass
        self._present_tex = self.ctx.texture((w, h), 4)
        self._present_tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self._present_fbo = self.ctx.framebuffer(color_attachments=[self._present_tex])
        self._present_size = (w, h)

    def _ensure_lm(self, w, h):
        div = 3 if self._mobile_fast else 2
        hw, hh = max(16, w // div), max(16, h // div)
        dtype = "f2" if look.enabled() and not self._mobile_fast else "f1"    # f2: lamps pass 1.0
        if self._lm_size == (hw, hh) and self._lm_fbo is not None and self._lm_tex.dtype == dtype:
            return
        import moderngl
        for o in (self._lm_fbo, self._lm_tex, self._gb_fbo, self._gb_tex):
            if o is not None:
                try:
                    o.release()
                except Exception:
                    pass
        self._lm_tex = self.ctx.texture((hw, hh), 4, dtype=dtype)
        self._gb_tex = self.ctx.texture((hw, hh), 4, dtype=self._color_dtype)
        for t in (self._lm_tex, self._gb_tex):
            t.filter = (moderngl.LINEAR, moderngl.LINEAR)
            t.repeat_x = t.repeat_y = False
        self._lm_fbo = self.ctx.framebuffer(color_attachments=[self._lm_tex])
        self._gb_fbo = self.ctx.framebuffer(color_attachments=[self._gb_tex])
        self._lm_size = (hw, hh)

    def _lut_tex(self, lut_arr):
        raw = np.ascontiguousarray(lut_arr, dtype=np.uint8)
        key = (raw.shape, hash(raw.tobytes()))
        tex = self._luts.get(key)
        if tex is not None:
            self._luts.move_to_end(key)
            return tex
        import moderngl
        # Expected shape (3, 256) -> transpose to (256, 3) RGB row
        rgb = np.ascontiguousarray(raw.T)
        tex = self.ctx.texture((256, 1), 3, rgb.tobytes(), alignment=1)
        tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        tex.repeat_x = tex.repeat_y = False
        if len(self._luts) >= 32:
            _k, old = self._luts.popitem(last=False)
            try:
                old.release()
            except Exception:
                pass
        self._luts[key] = tex
        return tex

    def _lut3d_tex(self, lut3d_arr):
        raw = np.ascontiguousarray(lut3d_arr, dtype=np.uint8)
        key = ("3d", raw.shape, hash(raw.tobytes()))
        tex = self._luts.get(key)
        if tex is not None:
            self._luts.move_to_end(key)
            return tex
        import moderngl
        # Expected (16, 16, 16, 3) [b, g, r, rgb] -> (16, 256, 3) [g, b*16+r, rgb]
        if raw.shape == (16, 16, 16, 3):
            strip = np.ascontiguousarray(raw.transpose(1, 0, 2, 3).reshape(16, 256, 3))
        else:
            strip = np.ascontiguousarray(raw.reshape(16, 256, 3))
        tex = self.ctx.texture((256, 16), 3, strip.tobytes(), alignment=1)
        tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        tex.repeat_x = tex.repeat_y = False
        if len(self._luts) >= 32:
            _k, old = self._luts.popitem(last=False)
            try:
                old.release()
            except Exception:
                pass
        self._luts[key] = tex
        return tex

    def _run_bloom(self, hdr_tex, w, h, knee, levels, uv_scale=(1.0, 1.0)):
        import moderngl
        ctx = self.ctx
        self._ensure_bloom(w, h)
        ctx.disable(moderngl.DEPTH_TEST | moderngl.BLEND | moderngl.CULL_FACE)
        lw, lh, ta0, fa0, tb0, fb0 = self._bloom_lvls[0]
        fa0.use()
        ctx.viewport = (0, 0, lw, lh)
        hdr_tex.use(location=0)
        self._bright_prog["u_src"].value = 0
        self._bright_prog["u_uv_scale"].value = uv_scale
        self._bright_prog["u_knee"].value = float(knee)
        self._bright_prog["u_cap"].value = 3.0 * _flash_scale()
        self._bright_vao.render(moderngl.TRIANGLE_STRIP)

        src_tex = ta0
        for i in range(levels):
            lw, lh, ta, fa, tb, fb = self._bloom_lvls[i]
            fb.use()
            ctx.viewport = (0, 0, lw, lh)
            # The horizontal blur must sample the PREVIOUS level's result, not
            # this level's ta (which is the vertical-blur write target and is
            # still uninitialised on the first frame). For i == 0 the two are
            # the same texture; for i >= 1 reading ta leaks whatever GPU memory
            # the texture was allocated over into the bloom -> pink frames.
            src_tex.use(location=0)
            self._blur_prog["u_src"].value = 0
            self._blur_prog["u_step"].value = (1.0 / lw, 0.0)
            self._blur_vao.render(moderngl.TRIANGLE_STRIP)
            fa.use()
            ctx.viewport = (0, 0, lw, lh)
            tb.use(location=0)
            self._blur_prog["u_step"].value = (0.0, 1.0 / lh)
            self._blur_vao.render(moderngl.TRIANGLE_STRIP)
            src_tex = ta

    def _render_grade3d(self, v, lights, ambient, dst_size):
        import moderngl
        try:
            from missions.m1.grade3d import lift_of
        except ImportError:
            def lift_of(amb):
                lo = min(amb)
                return tuple(int(2 + (c - lo) * 0.25) for c in amb)
        ctx = self.ctx
        dw, dh = dst_size
        # v.screen() always projects into canvas coordinates (v.size, typically 1000x700),
        # while the GPU lightmap FBO scales with dst_size (e.g. 240x168 on mobile).
        vw, vh = getattr(v, "size", dst_size)
        vw = float(max(1, vw))
        vh = float(max(1, vh))
        self._ensure_lm(dw, dh)
        lm_rows, gb_rows = [], []
        cap = None                  # row that limits the lights before it to 1.0 (look.py)

        def add_quad(rows, cx, cy, qw, qh, col, k, kind, cone=(0.0, 0.0, 0.0, 0.0)):
            if qw < 4.0 or qh < 4.0:
                return
            if cx + qw * 0.5 < 0 or cx - qw * 0.5 > vw or cy + qh * 0.5 < 0 or cy - qh * 0.5 > vh:
                return
            rows.append((
                cx / vw, 1.0 - cy / vh, (qw * 0.5) / vw, (qh * 0.5) / vh,
                col[0] * k / 255.0, col[1] * k / 255.0, col[2] * k / 255.0, float(kind),
                cone[0], cone[1], cone[2], cone[3],
            ))

        tgt = getattr(v, "tgt", None)
        tx0 = float(tgt[0]) if tgt is not None else 0.0
        tz0 = float(tgt[2]) if tgt is not None else 0.0
        cull_dist = tgt is not None

        for item in lights:
            kind = item[0]
            if kind == "cap":
                if lm_rows:
                    cap = len(lm_rows)
                    lm_rows.append((0.5, 0.5, 0.5, 0.5, 1.0, 1.0, 1.0, 4.0, 0.0, 0.0, 0.0, 0.0))
                continue
            if kind == "cone":
                _, pos, ang, col, reach_m, k = item
                x, _y, z = pos
                c = v.screen((x, 0.0, z))
                tip = v.screen((x + math.cos(ang) * reach_m, 0.0, z - math.sin(ang) * reach_m))
                if c is None or tip is None:
                    continue
                sr = math.hypot(tip[0] - c[0], tip[1] - c[1])
                if sr > 10.0:
                    sa = math.atan2(tip[1] - c[1], tip[0] - c[0])
                    add_quad(lm_rows, c[0], c[1], sr * 2.1, sr * 2.1, col, k, 3,
                             cone=(math.cos(sa), -math.sin(sa), sr, 12.0))
                continue
            _, pos, col, rad, k = item
            x, y, z = pos
            if cull_dist:
                lim = float(rad) + 24.0
                dx = x - tx0
                dz = z - tz0
                if dx * dx + dz * dz > lim * lim:
                    continue
            if kind == "pool":
                c = v.screen((x, 0.0, z))
                ex = v.screen((x + rad, 0.0, z))
                n, s = v.screen((x, 0.0, z + rad)), v.screen((x, 0.0, z - rad))
                if c is None or ex is None or n is None or s is None:
                    continue
                w = min(abs(ex[0] - c[0]) * 2.0, dw * 2.0)
                h = min(abs(s[1] - n[1]), dh * 2.0)
                add_quad(lm_rows, c[0], (n[1] + s[1]) * 0.5, w, h, col, k, 0)
                continue
            if kind == "fire":
                c = v.screen(pos)
                ex = v.screen((x + rad, y, z))
                if c is None or ex is None:
                    continue
                r_px = abs(ex[0] - c[0])
                add_quad(lm_rows, c[0], c[1], min(r_px * 3.0, dw * 2.0), min(r_px * 2.6, dh * 2.0),
                         col, k * 0.72, 0)
                hk = min(1.35, max(0.90, k * 1.15))
                add_quad(lm_rows, c[0], c[1], min(r_px * 1.15, dw * 2.0), min(r_px * 1.15, dh * 2.0),
                         (255, 250, 232), hk, 0)
                add_quad(gb_rows, c[0], c[1], min(r_px * 1.55, dw * 2.0), min(r_px * 1.45, dh * 2.0),
                         col, k * 0.36, 1)
                add_quad(gb_rows, c[0], c[1], min(r_px * 0.65, dw * 2.0), min(r_px * 0.65, dh * 2.0),
                         (255, 210, 118), k * 0.20, 1)
                continue
            c = v.screen(pos)
            ex = v.screen((x + rad, y, z))
            if c is None or ex is None:
                continue
            r_px = abs(ex[0] - c[0])
            if kind == "glow":
                add_quad(lm_rows, c[0], c[1], min(r_px * 2.0, dw * 2.0), min(r_px * 2.0, dh * 2.0),
                         col, k, 0)
                add_quad(gb_rows, c[0], c[1], min(r_px * 1.15, dw * 2.0), min(r_px * 1.15, dh * 2.0),
                         col, k * 0.46, 1)
            elif kind == "reflect":
                g = v.screen((x, 0.0, z))
                if g is not None:
                    add_quad(gb_rows, g[0], g[1] + r_px * 1.4,
                             min(r_px * 0.78, dw * 2.0), min(r_px * 3.4, dh * 2.0), col, k, 2)

        def draw_batch(fbo, clear_rgb, rows, cap=None):
            fbo.use()
            lm_w, lm_h = self._lm_size
            ctx.viewport = (0, 0, lm_w, lm_h)
            fbo.clear(clear_rgb[0], clear_rgb[1], clear_rgb[2], 1.0)
            if not rows:
                return
            n = len(rows)
            arr = np.empty((n * 6, 14), dtype=np.float32)
            arr[:, 0:2] = np.tile(_CORNERS, (n, 1))
            for i, row in enumerate(rows):
                arr[i * 6:(i + 1) * 6, 2:14] = row
            if arr.nbytes > self._lm_vbo.size:
                self._lm_vao.release()
                self._lm_vbo.release()
                self._lm_vbo = ctx.buffer(reserve=max(arr.nbytes, self._lm_vbo.size * 2), dynamic=True)
                self._lm_vao = ctx.vertex_array(
                    self._lm_prog, [(self._lm_vbo, "2f 4f 4f 4f", "in_corner", "in_rect", "in_col", "in_cone")]
                )
            self._lm_vbo.write(arr)
            ctx.disable(moderngl.DEPTH_TEST | moderngl.CULL_FACE)
            ctx.enable(moderngl.BLEND)
            ctx.blend_func = (moderngl.ONE, moderngl.ONE)
            if cap is None:
                self._lm_vao.render(moderngl.TRIANGLES, vertices=n * 6)
                return
            self._lm_vao.render(moderngl.TRIANGLES, vertices=cap * 6)
            ctx.blend_equation = moderngl.MIN
            self._lm_vao.render(moderngl.TRIANGLES, vertices=6, first=cap * 6)
            ctx.blend_equation = moderngl.FUNC_ADD
            if n > cap + 1:
                self._lm_vao.render(moderngl.TRIANGLES, vertices=(n - cap - 1) * 6, first=(cap + 1) * 6)

        draw_batch(self._lm_fbo, (ambient[0] / 255.0, ambient[1] / 255.0, ambient[2] / 255.0), lm_rows, cap)
        draw_batch(self._gb_fbo, (0.0, 0.0, 0.0), gb_rows)
        ctx.disable(moderngl.BLEND)
        lift = lift_of(ambient)
        return (lift[0] / 255.0, lift[1] / 255.0, lift[2] / 255.0)

    def _draw_final(self, fbo, post, read_size, alpha=False, rb=0,
                    uv_scale=(1.0, 1.0), quality_cap=3, bloom_cap=3, aa_on=False,
                    cam_fx=None):
        """Run the final grade/dither shader into ``fbo`` without reading back."""
        import moderngl
        ctx = self.ctx
        post = post or {}
        dw, dh = read_size
        q = min(_quality(), int(quality_cap))

        if self._mobile_fast:
            lm_on = False
            lift = (0.0, 0.0, 0.0)
            g3d = post.get("grade3d")
            if g3d is not None:
                v, lights, ambient = g3d
                lift = self._render_grade3d(v, lights, ambient, (dw, dh))
                lm_on = True
            lut_arr = post.get("lut")
            lut_on = lut_arr is not None
            lut3d_arr = post.get("lut3d")
            upgrade_on = os.environ.get("ACA_SHADER_UPGRADE", "1").strip().lower() not in ("0", "false", "off")
            lut3d_on = (lut3d_arr is not None) and upgrade_on

            fbo.use()
            ctx.viewport = (0, 0, dw, dh)
            ctx.color_mask = (True, True, True, True)
            ctx.disable(moderngl.DEPTH_TEST | moderngl.BLEND | moderngl.CULL_FACE)
            tex = self._color_tex
            tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
            tex.repeat_x = tex.repeat_y = False
            tex.use(location=0)
            fp = self._final_prog
            fp["u_hdr"].value = 0
            if lm_on:
                self._lm_tex.use(location=4)
                self._gb_tex.use(location=5)
            else:
                self._dummy_tex.use(location=4)
                self._dummy_tex.use(location=5)
            fp["u_lm"].value = 4
            fp["u_gbloom"].value = 5
            if lut_on:
                self._lut_tex(lut_arr).use(location=6)
            else:
                self._dummy_tex.use(location=6)
            fp["u_lut"].value = 6
            if lut3d_on:
                self._lut3d_tex(lut3d_arr).use(location=9)
            else:
                self._dummy_tex.use(location=9)
            fp["u_lut3d"].value = 9
            fp["u_uv_scale"].value = (float(uv_scale[0]), float(uv_scale[1]))
            fp["u_char_lift"].value = float(post.get("char_lift", 0.0))
            fp["u_desat"].value = float(post.get("desat", 0.0))
            fp["u_gamma"].value = float(post.get("gamma", 1.0))
            fp["u_vignette"].value = float(post.get("vignette", 0.0))
            fp["u_vig_mode"].value = int(post.get("vig_mode", 1))
            fp["u_lut_on"].value = lut_on
            fp["u_lut3d_on"].value = lut3d_on
            fp["u_lm_on"].value = lm_on
            fp["u_lift"].value = lift
            fp["u_alpha"].value = alpha
            fp["u_rb"].value = int(rb)
            self._final_vao.render(moderngl.TRIANGLE_STRIP)
            return

        bloom_str = float(post.get("bloom", 0.0)) if q > 0 else 0.0
        if bloom_str > 0.0 and _flash_scale() < 0.9:
            bloom_str = min(bloom_str, 0.35)
        bloom_lvls = min(int(bloom_cap), 3 if q >= 2 else (2 if q == 1 else 0))
        if bloom_str > 0.005 and bloom_lvls > 0:
            self._run_bloom(self._color_tex, self._color_tex.width, self._color_tex.height,
                            post.get("bloom_knee", 1.0), bloom_lvls, uv_scale=uv_scale)
        else:
            bloom_lvls = 0

        lm_on = False
        lift = (0.0, 0.0, 0.0)
        g3d = post.get("grade3d")
        if g3d is not None:
            v, lights, ambient = g3d
            lift = self._render_grade3d(v, lights, ambient, (dw, dh))
            lm_on = True

        lut_arr = post.get("lut")
        lut_on = lut_arr is not None
        lut3d_arr = post.get("lut3d")
        upgrade_on = os.environ.get("ACA_SHADER_UPGRADE", "1").strip().lower() not in ("0", "false", "off")
        lut3d_on = (lut3d_arr is not None) and upgrade_on

        fbo.use()
        ctx.viewport = (0, 0, dw, dh)
        ctx.color_mask = (True, True, True, True)
        ctx.disable(moderngl.DEPTH_TEST | moderngl.BLEND | moderngl.CULL_FACE)
        tex = self._color_tex
        tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        tex.repeat_x = tex.repeat_y = False
        tex.use(location=0)
        fp = self._final_prog
        fp["u_hdr"].value = 0

        if bloom_str > 0.005 and bloom_lvls > 0:
            self._bloom_lvls[0][2].use(location=1)
            self._bloom_lvls[1][2].use(location=2)
            self._bloom_lvls[2][2].use(location=3)
        else:
            self._dummy_tex.use(location=1)
            self._dummy_tex.use(location=2)
            self._dummy_tex.use(location=3)
        fp["u_b0"].value = 1
        fp["u_b1"].value = 2
        fp["u_b2"].value = 3

        if lm_on:
            self._lm_tex.use(location=4)
            self._gb_tex.use(location=5)
        else:
            self._dummy_tex.use(location=4)
            self._dummy_tex.use(location=5)
        fp["u_lm"].value = 4
        fp["u_gbloom"].value = 5

        if lut_on:
            self._lut_tex(lut_arr).use(location=6)
        else:
            self._dummy_tex.use(location=6)
        fp["u_lut"].value = 6

        if getattr(self, "_aux_tex", None) is not None:
            self._aux_tex.use(location=7)
        else:
            self._dummy_tex.use(location=7)
        fp["u_aux"].value = 7

        if getattr(self, "_pdepth_tex", None) is not None:
            self._pdepth_tex.use(location=8)
        else:
            self._white_tex.use(location=8)
        fp["u_pdepth"].value = 8

        if lut3d_on:
            self._lut3d_tex(lut3d_arr).use(location=9)
        else:
            self._dummy_tex.use(location=9)
        fp["u_lut3d"].value = 9

        fp["u_char_lift"].value = float(post.get("char_lift", 0.0))
        fp["u_desat"].value = float(post.get("desat", 0.0))

        sw, sh = self._src_size
        fp["u_src_size"].value = (float(sw), float(sh))
        fp["u_dst_size"].value = (float(dw), float(dh))
        fp["u_uv_scale"].value = (float(uv_scale[0]), float(uv_scale[1]))
        fp["u_bloom"].value = bloom_str if bloom_lvls > 0 else 0.0
        fp["u_bloom_levels"].value = bloom_lvls
        look_on = look.enabled()
        fp["u_look"].value = 1.0 if look_on else 0.0
        fp["u_edge"].value = (float(post.get("edge", look.EDGE)) if look_on and not alpha
                              and getattr(self, "_pdepth_tex", None) is not None
                              and getattr(self, "_aux_tex", None) is not None else 0.0)
        roll_on = bool(self._hdr or post.get("hdr_rolloff") or bloom_str > 0.005)
        fp["u_rolloff"].value = (2.0 if upgrade_on else 1.0) if roll_on else 0.0
        fp["u_distortion"].value = float(post.get("distortion", 0.0)) if q >= 2 else 0.0
        fp["u_gamma"].value = float(post.get("gamma", 1.0))
        fp["u_vignette"].value = float(post.get("vignette", 0.0))
        fp["u_vig_mode"].value = int(post.get("vig_mode", 1))
        grain = float(post.get("grain", 0.0))
        if grain > 0.0 and not _film_grain_on():
            grain = 0.0
        fp["u_grain"].value = grain
        fp["u_grain_seed"].value = float(int(post.get("grain_seed", 0)) & 0xFFFF)
        fp["u_dither_step"].value = float(post.get("dither_step", 0.0))
        fp["u_scanlines"].value = float(post.get("scanlines", 0.0))
        fp["u_lut_on"].value = lut_on
        fp["u_lut3d_on"].value = lut3d_on
        fp["u_lm_on"].value = lm_on
        fp["u_lift"].value = lift
        fp["u_alpha"].value = alpha
        fp["u_rb"].value = int(rb)
        fp["u_aa_on"].value = bool(
            aa_on and upgrade_on and _gfx_flag("gfx_aa", True) and q >= 1 and not alpha
            and getattr(self, "_pdepth_tex", None) is not None
            and getattr(self, "_aux_tex", None) is not None
        )
        # Camera & weather immersion FX (lens rain, frost rim, heat shimmer, ADS/cutscene DoF)
        fx_ok = (upgrade_on and q >= 2 and not alpha and _gfx_flag("gfx_camera_fx", True)
                 and cam_fx is not None)
        if fx_ok:
            lr, lf, t_fx, dof_s, dof_f, heat_uv, heat_str = cam_fx
            fp["u_cam_fx"].value = (lr, lf, t_fx, dof_s)
            fp["u_dof_focus"].value = dof_f
            fp["u_heat"].value = heat_uv
            fp["u_heat_str"].value = heat_str
        else:
            fp["u_cam_fx"].value = (0.0, 0.0, 0.0, 0.0)
            fp["u_dof_focus"].value = 0.0
            fp["u_heat"].value = [(0.0, 0.0, 0.0, 0.0)] * 4
            fp["u_heat_str"].value = [0.0, 0.0, 0.0, 0.0]
        self._final_vao.render(moderngl.TRIANGLE_STRIP)

    @staticmethod
    def _pack_cam_fx(r, post):
        if int(getattr(r, "cam_fx_cap", 1)) <= 0:
            return None
        lr = float(getattr(r, "lens_rain", 0.0))
        lf = float(getattr(r, "lens_frost", 0.0))
        dof_s = float(getattr(r, "dof_strength", 0.0))
        if post and "dof" in post:
            dof_s = max(dof_s, float(post.get("dof", 0.0)))
        dof_f = float(getattr(r, "dof_focus", 0.0))
        if post and "dof_focus" in post:
            dof_f = float(post.get("dof_focus", 0.0))
        heats = getattr(r, "heat_sources", None) or ()
        if lr <= 0.005 and lf <= 0.005 and dof_s <= 0.005 and not heats:
            return None
        red = _reduced_motion()
        frozen = os.environ.get("ACA_FREEZE", "") == "1"
        if red:
            dof_s = 0.0
            lr *= 0.35
        if frozen or red:
            t_fx = 0.0
        else:
            try:
                from engine.core import now_s
                t_fx = float(now_s())
            except Exception:
                t_fx = 0.0
        heat_uv = [(0.0, 0.0, 0.0, 0.0)] * 4
        heat_str = [0.0, 0.0, 0.0, 0.0]
        if heats:
            cam = r.cam
            rgt = r.right
            up = r.up
            fwd = r.fwd
            foc = float(r.focal)
            hw = max(1.0, float(r.w) * 0.5)
            hh = max(1.0, float(r.h) * 0.5)
            cands = []
            for h in heats:
                hx, hy, hz = float(h[0]), float(h[1]), float(h[2])
                rad_m = float(h[3]) if len(h) > 3 else 1.1
                st = float(h[4]) if len(h) > 4 else 0.75
                dx, dy, dz = hx - cam[0], hy - cam[1], hz - cam[2]
                z = dx * fwd[0] + dy * fwd[1] + dz * fwd[2]
                if z <= 0.4 or z > 48.0:
                    continue
                x = dx * rgt[0] + dy * rgt[1] + dz * rgt[2]
                y = dx * up[0] + dy * up[1] + dz * up[2]
                u = (x / z) * (foc / hw) * 0.5 + 0.5
                v = (y / z) * (foc / hh) * 0.5 + 0.5
                r_uv = max(0.025, min(0.32, (rad_m / z) * (foc / hw) * 0.5))
                if -0.25 <= u <= 1.25 and -0.35 <= v <= 1.25:
                    cands.append((z, u, v, r_uv, st * (0.35 if red else 1.0)))
            cands.sort(key=lambda item: item[0])
            for i, (z, u, v, r_uv, st) in enumerate(cands[:4]):
                heat_uv[i] = (u, v, r_uv, z)
                heat_str[i] = st
        return (lr, lf, t_fx, dof_s, dof_f, heat_uv, heat_str)

    def bind_source(self, color_tex, src_size, hdr, aux_tex=None, pdepth_tex=None):
        """Bind the renderer's HDR colour attachment for this resolve."""
        self._color_tex = color_tex
        self._src_size = tuple(src_size)
        self._hdr = bool(hdr)
        self._aux_tex = aux_tex
        self._pdepth_tex = pdepth_tex

    def read_pdepth_u8(self, r):
        """GLES-safe physical depth -> (h, w) top-down uint8 (0..254 at 255/64 m)."""
        if not self._has_pdepth:
            return np.full((r.h, r.w), 254, dtype=np.uint8)
        import moderngl
        if self._pdepth8_prog is None:
            from .gles import compile_program as _compile_program
            self._pdepth8_prog = _compile_program(
                self.ctx, vertex_shader=_FULL_VERT, fragment_shader=_PDEPTH8_FRAG
            )
            self._pdepth8_vao = self.ctx.vertex_array(
                self._pdepth8_prog, [(self._quad_vbo, "2f", "in_pos")]
            )
        w, h = r.w, r.h
        self._ensure_present(w, h)
        self._present_fbo.use()
        self.ctx.viewport = (0, 0, w, h)
        self.ctx.color_mask = (True, True, True, True)
        self.ctx.disable(moderngl.DEPTH_TEST | moderngl.BLEND | moderngl.CULL_FACE)
        r._pdepth.use(location=0)
        self._pdepth8_prog["u_pdepth"].value = 0
        self._pdepth8_prog["u_uv_scale"].value = getattr(r, "_uv_scale", (1.0, 1.0))
        self._pdepth8_vao.render(moderngl.TRIANGLE_STRIP)
        px = self._present_fbo.read(components=4, alignment=1)
        return np.frombuffer(px, dtype=np.uint8).reshape(h, w, 4)[::-1, :, 0].copy()

    def read_depth_f32(self, r):
        """GLES-safe depth buffer -> (h, w) top-down float32 via 24-bit RGBA8 pack."""
        import moderngl
        if self._depth_pack_prog is None:
            from .gles import compile_program as _compile_program
            self._depth_pack_prog = _compile_program(
                self.ctx, vertex_shader=_FULL_VERT, fragment_shader=_DEPTH_PACK_FRAG
            )
            self._depth_pack_vao = self.ctx.vertex_array(
                self._depth_pack_prog, [(self._quad_vbo, "2f", "in_pos")]
            )
        w, h = r.w, r.h
        self._ensure_present(w, h)
        self._present_fbo.use()
        self.ctx.viewport = (0, 0, w, h)
        self.ctx.color_mask = (True, True, True, True)
        self.ctx.disable(moderngl.DEPTH_TEST | moderngl.BLEND | moderngl.CULL_FACE)
        r._depth.use(location=0)
        self._depth_pack_prog["u_depth"].value = 0
        self._depth_pack_prog["u_uv_scale"].value = getattr(r, "_uv_scale", (1.0, 1.0))
        self._depth_pack_vao.render(moderngl.TRIANGLE_STRIP)
        px = self._present_fbo.read(components=4, alignment=1)
        rgba = np.frombuffer(px, dtype=np.uint8).reshape(h, w, 4)[::-1].astype(np.float32)
        return rgba[:, :, 0] / 255.0 + rgba[:, :, 1] / 65025.0 + rgba[:, :, 2] / 16581375.0

    def _pbo_enabled(self):
        if not self._mobile_fast or not self._pbo_ok:
            return False
        if os.environ.get("ACA_FREEZE", "") == "1":
            return False
        env = os.environ.get("ACA_MOBILE_PBO", "1").strip().lower()
        return env not in ("0", "false", "off")

    def invalidate_pbo(self):
        """Force the next mobile frame to read back synchronously (on scene cuts)."""
        self._pbo_primed = False

    def _drop_pbos(self):
        if self._pbos:
            for b in self._pbos:
                try:
                    b.release()
                except Exception:
                    pass
        self._pbos = None
        self._pbo_key = None
        self._pbo_idx = 0
        self._pbo_primed = False

    def _ensure_mob_surf(self, w, h, like_surface):
        key = (int(w), int(h), like_surface.get_bitsize(), like_surface.get_masks())
        if self._mob_surf is not None and self._mob_surf_key == key:
            return self._mob_surf
        self._mob_surf = pygame.Surface((int(w), int(h)), 0, like_surface)
        self._mob_surf_key = key
        return self._mob_surf

    def render_to(self, r, target_surface, post=None, read_size=None):
        """Run HDR bloom, grade, lightmap, dither, and crisp upscale -> target_surface."""
        post = post or {}
        alpha = bool(target_surface.get_flags() & pygame.SRCALPHA)
        src_tex = getattr(r, "_active_color_tex", None) or r._color
        self.bind_source(
            src_tex, (r.w, r.h), getattr(r, "hdr", False),
            getattr(r, "_aux", None), getattr(r, "_pdepth", None),
        )
        uv_scale = getattr(r, "_uv_scale", (1.0, 1.0))
        is_mob = bool(getattr(r, "_mobile_fast", False))
        q_cap = 0 if is_mob else int(getattr(r, "post_quality_cap", 3))
        b_cap = 0 if is_mob else int(getattr(r, "bloom_cap", 3))
        aa_on = (not is_mob) and bool(getattr(r, "aa_enabled", True)) and int(getattr(r, "aa_cap", 1)) > 0
        cam_fx = None if (alpha or is_mob) else self._pack_cam_fx(r, post)
        if "grade3d" not in post and "edge" not in post:      # no light map = a free camera, not the top-down view
            post = dict(post, edge=look.SCENE_EDGE)

        # On mobile/GLES fast mode, resolve and read back at the smaller internal
        # (r.w, r.h) buffer (286-645 KB instead of 2.8 MB 1000x700), optionally
        # overlapped via double-buffered async PBO DMA, then ARM64 NEON-scale up.
        if is_mob and not alpha and read_size is None:
            dw, dh = int(r.w), int(r.h)
            tw, th = target_surface.get_size()
            need_scale = (dw, dh) != (tw, th)
            dst_surf = self._ensure_mob_surf(dw, dh, target_surface) if need_scale else target_surface
            self._ensure_present(dw, dh)
            rb_mode = 1 if _raw_bgrx(dst_surf) else (2 if _raw_rgbx(dst_surf) else 0)
            self._draw_final(self._present_fbo, post, (dw, dh), False, rb=rb_mode,
                             uv_scale=uv_scale, quality_cap=q_cap, bloom_cap=b_cap,
                             aa_on=False, cam_fx=None)
            used_pbo = False
            if rb_mode and self._pbo_enabled() and not post.get("sync_readback", False):
                nbytes = dw * dh * 4
                pkey = (id(r), dw, dh, rb_mode)
                try:
                    if self._pbos is None or self._pbo_key != pkey:
                        self._drop_pbos()
                        self._pbos = (
                            self.ctx.buffer(reserve=nbytes),
                            self.ctx.buffer(reserve=nbytes),
                        )
                        self._pbo_key = pkey
                        self._pbo_idx = 0
                        self._pbo_primed = False
                    if not self._pbo_primed:
                        # Frame 0 / resolution change / cut: immediate sync read + prime PBO 0
                        self._present_fbo.read_into(dst_surf.get_view("1"), components=4, alignment=1)
                        self._present_fbo.read_into(self._pbos[0], components=4, alignment=1)
                        self._pbo_idx = 1
                        self._pbo_primed = True
                    else:
                        cur = self._pbo_idx
                        prev = cur ^ 1
                        # Kick async GPU->PBO pack for frame N, copy completed frame N-1
                        self._present_fbo.read_into(self._pbos[cur], components=4, alignment=1)
                        self._pbos[prev].read_into(dst_surf.get_view("1"))
                        self._pbo_idx = prev
                    used_pbo = True
                except Exception:
                    self._drop_pbos()
                    self._pbo_ok = False
                    self._present_fbo.read_into(dst_surf.get_view("1"), components=4, alignment=1)
            elif rb_mode:
                self._present_fbo.read_into(dst_surf.get_view("1"), components=4, alignment=1)
            else:
                px = self._present_fbo.read(components=4, alignment=1)
                dst_surf.blit(pygame.image.frombytes(px, (dw, dh), "RGBX", True), (0, 0))
            if need_scale:
                pygame.transform.scale(dst_surf, (tw, th), target_surface)
            if isinstance(getattr(r, "stats", None), dict):
                r.stats["readback_bytes"] = dw * dh * 4
                r.stats["readback_size"] = (dw, dh)
                r.stats["pbo"] = used_pbo
            return

        dw, dh = read_size or target_surface.get_size()
        self._ensure_present(dw, dh)
        rb_mode = 0
        if not alpha and (dw, dh) == target_surface.get_size():
            if _raw_bgrx(target_surface):
                rb_mode = 1
            elif _raw_rgbx(target_surface):
                rb_mode = 2
        if rb_mode:
            self._draw_final(self._present_fbo, post, (dw, dh), False, rb=rb_mode,
                             uv_scale=uv_scale, quality_cap=q_cap, bloom_cap=b_cap,
                             aa_on=aa_on, cam_fx=cam_fx)
            self._present_fbo.read_into(target_surface.get_view("1"), components=4, alignment=1)
            return
        self._draw_final(self._present_fbo, post, (dw, dh), alpha,
                         uv_scale=uv_scale, quality_cap=q_cap, bloom_cap=b_cap,
                         aa_on=aa_on, cam_fx=cam_fx)
        px = self._present_fbo.read(components=4, alignment=1)
        if alpha:
            img = pygame.image.frombytes(px, (dw, dh), "RGBA", True)
            target_surface.fill((0, 0, 0, 0))
            target_surface.blit(img, (0, 0), special_flags=pygame.BLEND_RGBA_ADD)
        else:
            target_surface.blit(pygame.image.frombytes(px, (dw, dh), "RGBX", True), (0, 0))

    def render_alpha_to_fbo(self, fbo, post, read_size, alpha=True):
        """Draw the final pass with real alpha into ``fbo`` (no readback)."""
        self._draw_final(fbo, post, tuple(read_size), alpha)

    def release(self):
        self._drop_bloom()
        self._drop_atmos()
        self._drop_pbos()
        self._mob_surf = None
        self._mob_surf_key = None
        for o in (self._present_fbo, self._present_tex, self._lm_fbo, self._lm_tex,
                  self._gb_fbo, self._gb_tex, self._bg_tex, self._dummy_tex,
                  self._white_tex, self._ssao_vao, self._ssao_blur_vao,
                  self._vol_vao, self._vol_blur_vao, self._atmos_vao,
                  self._clear_vao, self._dclear_vao, self._bg_vao, self._bright_vao,
                  self._blur_vao, self._final_vao, self._lm_vao, self._pdepth8_vao,
                  self._depth_pack_vao, self._quad_vbo, self._lm_vbo,
                  self._cover_vao, self._cover_fbo):
            if o is not None:
                try:
                    o.release()
                except Exception:
                    pass
        for tex in self._luts.values():
            try:
                tex.release()
            except Exception:
                pass
        self._luts.clear()