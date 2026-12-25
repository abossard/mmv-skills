/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Field, calm: still water and wide level forms that breathe. Variant: 0 rings on a lake, 1 silk swells, 2 floating stones, 3 silk swells. ParamA size of the sun, the swells, the stones or the opening, ParamB horizon height. Beat: rings travel, forms float and breathe. Kick: light on the crests and edges. Snare: the line of light on the horizon or the edges. Hat: glints. Bass: ripple and swell height. Energy: clouds. Tension: the surface goes still and the forms draw together. Drop: one wide ring and an open sun.",
  "CREDIT": "mmv-skills",
  "CATEGORIES": ["field"],
  "INPUTS": [
    {"NAME": "Beat", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 100000},
    {"NAME": "Kick", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Snare", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Hat", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Bass", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Energy", "TYPE": "float", "DEFAULT": 0.3, "MIN": 0, "MAX": 1},
    {"NAME": "Tension", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Drop", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "ParamA", "TYPE": "float", "DEFAULT": 0.5, "MIN": 0, "MAX": 1},
    {"NAME": "ParamB", "TYPE": "float", "DEFAULT": 0.5, "MIN": 0, "MAX": 1},
    {"NAME": "Variant", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 3}
  ]
}*/

// Output is three light amounts: r main, g accent, b white. All lengths are in screen heights.

#define TAU 6.2831853

float hash(vec2 p) {
    vec3 q = fract(p.xyx * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + 1.0), f.x), f.y);
}

float fbm(vec2 p) {
    return noise(p) * 0.57 + noise(p * 2.13 + 7.1) * 0.29 + noise(p * 4.37 + 3.7) * 0.14;
}

// The sky over the water: q.x across, q.y above the horizon.
vec3 sky(vec2 q, float sun) {
    float high = max(q.y, 0.0);
    float warp = noise(vec2(q.x * 1.3 - Beat * 0.015, high * 3.0));
    float cloud = fbm(vec2(q.x * 0.9 + Beat * 0.010 + warp * 0.8, high * 8.0 + warp * 2.2 + q.x * q.x * 1.5));
    cloud = smoothstep(0.40, 0.80, cloud) * smoothstep(0.01, 0.12, high);
    vec3 light = vec3(0.04 + 0.34 * exp(-high * 3.2) + cloud * (0.14 + 0.22 * Energy), 0.0, 0.0);
    float away = length(q - vec2(0.0, 0.17));
    float glow = exp(-away / (0.22 + 0.20 * Drop)) * 0.55 + exp(-high * 11.0) * (0.22 + 0.04 * Snare);
    light = mix(light, vec3(0.04, 0.55, 0.0), clamp(glow + cloud * glow, 0.0, 1.0));
    float disc = smoothstep(sun + 0.0016, sun - 0.0016, away);
    float face = 0.86 + 0.14 * smoothstep(-sun, sun, q.y - 0.17);
    return mix(light, vec3(0.05, 0.80 * face, 0.06), disc * (1.0 - 0.7 * cloud));
}

// One smooth floating stone over the sky; returns the sky or the stone.
vec3 stone(vec3 behind, vec2 q, vec2 centre, vec2 half_size, float seed, float px) {
    vec2 u = (q - centre) / half_size;
    float bulge = 1.0 + 0.10 * (noise(u * 1.6 + seed) - 0.5);
    vec2 flat_below = u * vec2(1.0, u.y < 0.0 ? 1.30 : 1.0);
    float r = pow(pow(abs(flat_below.x), 2.15) + pow(abs(flat_below.y), 2.15), 1.0 / 2.15) / bulge;
    float cover = smoothstep(px * 1.5, -px * 1.5, (r - 1.0) * min(half_size.x, half_size.y));
    vec3 n = vec3(u / bulge, sqrt(max(1.0 - r * r, 0.0)));
    float top = max(dot(n, normalize(vec3(-0.25, 0.85, 0.35))), 0.0);
    float under = max(-n.y, 0.0);
    float rim = pow(1.0 - n.z, 3.0);
    float skin = fbm(u * vec2(3.0, 7.0) + seed + fbm(u * 2.0 + seed) * 2.0);
    vec3 body = vec3(0.05 + 0.48 * top * (0.7 + 0.6 * skin) + under * 0.20, rim * (0.25 + 0.55 * top + 0.4 * Snare), 0.0);
    body.g += under * under * 0.22;
    return mix(behind, body, cover);
}

vec3 stones(vec2 q, float px, float sun) {
    vec3 light = sky(q, sun);
    float size = mix(0.75, 1.35, ParamA);
    float gather = 1.0 - 0.35 * Tension;
    float lift = Beat * TAU / 32.0;
    light = stone(light, q, vec2(-0.60 * gather, 0.17 + 0.025 * sin(lift + 2.0)), vec2(0.30, 0.20) * size, 3.0, px);
    light = stone(light, q, vec2(0.66 * gather, 0.30 + 0.030 * sin(lift + 4.0)), vec2(0.13, 0.11) * size, 8.0, px);
    light = stone(light, q, vec2(0.20 * gather, 0.11 + 0.018 * sin(lift)), vec2(0.40, 0.13) * size, 15.0, px);
    return light;
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = (isf_FragNormCoord - 0.5) * vec2(aspect, 1.0);
    float shape = floor(Variant + 0.5);
    if (shape > 2.5) shape = 1.0;                                                // 3 reads as a loading screen
    float still = 1.0 - 0.8 * Tension;
    vec3 light;

    if (shape < 0.5 || (shape > 1.5 && shape < 2.5)) {          // water: the lake and the stones
        float horizon = mix(-0.04, 0.20, ParamB);
        float sun = mix(0.05, 0.19, ParamA) * (1.0 + 0.5 * Drop);
        float d = horizon - p.y;
        if (d < 0.0) {
            light = shape < 0.5 ? sky(vec2(p.x, -d), sun) : stones(vec2(p.x, -d), px, 0.55 * sun);
        } else {
            float z = 0.22 / (d + 0.006);                       // distance on the water
            vec2 w = vec2(p.x * z, z);
            vec2 slope = vec2(0.0);
            float crest = 0.0;
            for (int i = 0; i < 3; i++) {
                float n = float(i);
                vec2 from = w - (n < 0.5 ? vec2(-0.30, 0.55) : n < 1.5 ? vec2(0.75, 1.05) : vec2(-0.45, 2.3));
                float r = max(length(from), 0.001);
                float wave = r * TAU / (0.15 + 0.03 * n) - Beat * TAU / (4.0 + n);
                float k = TAU / (0.15 + 0.03 * n) * z * z / 0.22 * px;     // radians in one pixel
                float amp = exp(-r * (1.1 - 0.3 * n)) / (1.0 + 2.5 * k * k) * smoothstep(0.0, 0.12, r);
                slope += from / r * cos(wave) * amp;
                crest += pow(max(sin(wave), 0.0), 8.0) * amp;
            }
            float far = exp(-pow(z - mix(3.5, 0.3, Drop), 2.0) * 3.0) * Drop;
            slope.y += far * 0.8;
            vec2 ruffle = vec2(noise(w * vec2(3.0, 9.0) + Beat * 0.09), noise(w * vec2(2.0, 14.0) - Beat * 0.07)) - 0.5;
            slope = slope * (0.55 + 0.9 * Bass) * still + ruffle * 0.55 / (1.0 + z * z * 0.6) * (0.4 + 0.6 * still);
            float row = noise(vec2(p.x * 5.0, z * 30.0 - Beat * 0.20)) - 0.5;
            row *= 1.0 / (1.0 + pow(z * z * 140.0 * px, 2.0));
            vec2 q = vec2(p.x + slope.x * 0.05 / (0.6 + z) + row * (0.015 + 0.08 * d) * (0.3 + 0.7 * still),
                          d * 0.80 + slope.y * 0.07 / (0.6 + z));
            light = shape < 0.5 ? sky(q, -1.0) : stones(q, px * (1.0 + 6.0 * d), -1.0);     // the sun on water is a path
            float deep = smoothstep(0.0, 0.7, d);
            light *= 0.90 - 0.30 * deep;
            light.r += 0.05 * deep + 0.10 * slope.y;
            light.g += crest * (0.22 + 0.30 * Kick) * still + far * 0.20;
            // short level slivers that come toward the viewer
            float sliver = noise(vec2(p.x * 11.0 / (0.4 + 2.0 * d), z * 48.0 - Beat * 0.25));
            sliver = mix(0.45, smoothstep(0.40, 0.75, sliver), 1.0 / (1.0 + pow(z * z * 220.0 * px, 2.0)));
            float wide = sun * (0.75 + 0.9 * d) + 0.012;
            float column = exp(-pow(abs(p.x + slope.x * 0.03) / wide, 2.5)) * exp(-d * 2.2);
            light.g += column * (0.10 + 0.85 * sliver) * (shape < 0.5 ? 0.85 : 0.40);
        }
        float line = exp(-abs(d) / (0.0016 + 0.0012 * Snare)) * exp(-p.x * p.x * 1.2);
        light.g += line * (0.20 + 0.12 * Snare);
        vec2 cell = vec2(p.x * 46.0, 8.0 / (d + 0.05));
        vec2 f = fract(cell) - 0.5;
        float glint = step(0.90, hash(floor(cell) + floor(Beat * 2.0) * 7.0)) * exp(-f.x * f.x * 24.0 - f.y * f.y * 30.0)
            * step(0.0, d) * exp(-p.x * p.x * 7.0) * smoothstep(0.01, 0.06, d) * (1.0 - smoothstep(0.1, 0.45, d));
        light.gb += glint * (0.15 + 0.75 * Hat) * vec2(0.9, 0.45);
    } else if (shape < 1.5) {                                   // silk swells
        float level = mix(-0.10, 0.10, ParamB);
        light = vec3(0.05 + 0.30 * smoothstep(-0.1, 0.5, p.y), 0.30 * exp(-length(p - vec2(0.25, 0.42)) * 3.0), 0.0);
        for (int i = 0; i < 7; i++) {
            float n = float(i);
            float x = p.x + Beat * (0.004 + 0.0014 * n) * (mod(n, 2.0) < 0.5 ? 1.0 : -1.0);
            float swell = (0.035 + 0.055 * ParamA + 0.05 * Bass) * still + 0.012;
            float wave = sin(x * (1.5 + 0.23 * n) + n * 2.4 + Beat * TAU / 64.0)
                       + 0.55 * sin(x * (2.9 - 0.17 * n) + n * 5.1 - Beat * TAU / 48.0);
            float edge = 0.40 - n * 0.135 + level + wave * swell * (0.6 + 0.12 * n)
                       + 0.012 * sin(Beat * TAU / 16.0 + n) + 0.10 * Drop * sin(x * 2.0 + n);
            float under = edge - p.y;                           // above 0: below the edge of this sheet
            float cover = smoothstep(-px * 1.5, px * 1.5, under);
            float inside = max(under, 0.0);
            float fibre = noise(vec2(x * 1.4 + n * 9.0, inside * 55.0 + noise(vec2(x * 3.0, n)) * 3.0));
            float body = exp(-inside / 0.085);
            float fold = 0.5 + 0.5 * sin(x * 2.2 + n * 1.7 + inside * 5.0 - Beat * TAU / 32.0);
            float side = mod(n, 3.0) < 0.5 ? 1.0 : 0.0;
            vec3 sheet = vec3(0.03 + body * (0.25 + 0.42 * fold) * (1.0 - 0.6 * side),
                              body * (0.05 + 0.40 * side) * (0.4 + 0.6 * fold), 0.0);
            sheet *= 0.78 + 0.44 * fibre;
            float lip = exp(-inside / 0.0035) * (0.30 + 0.40 * fold + 0.45 * Snare);
            sheet.g += lip * 0.55;
            sheet.b += lip * fold * 0.10;
            light = mix(light, sheet, cover * 0.94);
            light.g += exp(-abs(under) / 0.020) * (1.0 - cover) * 0.08 * Kick;
        }
        vec2 cell = p * 13.0 + vec2(Beat * 0.05, -Beat * 0.03);
        vec2 offset = fract(cell) - 0.5 - (vec2(hash(floor(cell)), hash(floor(cell) + 4.0)) - 0.5) * 0.6;
        light.gb += step(0.92, hash(floor(cell) + 2.0)) * exp(-dot(offset, offset) * 140.0) * (0.10 + 0.8 * Hat);
    } else {                                                    // nested openings to the sky
        float breathe = sin(Beat * TAU / 32.0);
        vec2 centre = vec2(0.0, 0.03 + (ParamB - 0.5) * 0.14);
        vec2 q = p - centre;
        float round = 0.20 + 0.05 * breathe;
        vec2 opening = vec2(0.26, 0.17) * mix(0.6, 1.4, ParamA) * (1.0 + 0.04 * breathe + 0.22 * Drop - 0.20 * Tension);
        vec2 e = abs(q) - opening + round * 0.5;
        float d = length(max(e, 0.0)) + min(max(e.x, e.y), 0.0) - round * 0.5;
        float gap = 0.23;
        float out_by = max(d, 0.0);
        float ring = out_by / gap - Beat / 32.0;                // the frames drift outward, one in 32 beats
        float n = floor(ring), f = fract(ring);
        float aa = px / gap * 1.5;
        f = mix(f, 0.5, smoothstep(1.0 - aa, 1.0, f));
        float falloff = exp(-out_by * (1.8 - 0.5 * Bass));
        float up = 0.5 + 0.5 * clamp(q.y / (length(q) + 0.001), -1.0, 1.0);
        float odd = mod(n, 2.0);
        float step_light = exp(-f * 3.2);                       // lit at the inner lip of each frame
        float floor_side = smoothstep(0.55, -0.45, q.y);
        vec3 wall = vec3(0.04 + step_light * (0.20 + 0.14 * up) * (0.6 + 0.4 * odd) + 0.30 * falloff * (0.4 + 0.6 * up),
                         floor_side * falloff * 0.62 + step_light * (1.0 - odd) * 0.08 * falloff, 0.0);
        wall *= 0.90 + 0.20 * fbm(q * 5.0 + vec2(0.0, Beat * 0.02));
        wall.g += step_light * step_light * step_light * (0.10 + 0.30 * Kick * falloff + 0.25 * Snare * (1.0 - up));
        float h = clamp((q.y + opening.y) / (2.0 * opening.y), 0.0, 1.0);
        float cloud = smoothstep(0.42, 0.82, fbm(vec2(q.x * 2.2 - Beat * 0.02, q.y * 7.0 + fbm(q * 3.0) * 2.0)));
        vec3 window = mix(vec3(0.04, 0.72, 0.0), vec3(0.42, 0.04, 0.0), smoothstep(0.0, 0.85, h));
        window += cloud * (0.08 + 0.20 * Energy) * vec3(0.6, 1.0, 0.25);
        vec2 cell = q * 30.0 + vec2(0.0, -Beat * 0.1);
        vec2 offset = fract(cell) - 0.5;
        window.b += step(0.93, hash(floor(cell))) * exp(-dot(offset, offset) * 60.0) * Hat * 0.6;
        float lip = exp(-abs(d) / (0.004 + 0.004 * Snare));
        light = mix(window, wall, smoothstep(-px * 1.5, px * 1.5, d)) + vec3(0.0, 0.45, 0.10) * lip;
    }

    light /= 1.0 + (shape > 1.5 && shape < 2.5 ? 1.1 : 0.50) * Drop + 0.15 * Energy;   // the grade adds lift and glow
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
