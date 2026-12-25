/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Field, joy: huge cut-paper fronds that leap up and fill the screen, after the late collages of Matisse. Variant: 0 one sheaf from below, 1 sheaves from two corners, 2 fronds that float upward, 3 a burst from one heart. ParamA lobe size, ParamB fan width. Beat: the fronds sway, rise and turn. Kick: they spring longer. Snare: the lobes spread. Hat: seeds catch light. Bass: fatter lobes. Energy: front light. Tension: the sheaf closes. Drop: it bursts open.",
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

float hash(float n) { return fract(sin(n * 127.1 + 3.7) * 43758.5453); }

float noise(vec2 x) {
    vec2 i = floor(x), f = fract(x);
    f = f * f * (3.0 - 2.0 * f);
    float n = dot(i, vec2(1.0, 57.0));
    return mix(mix(hash(n), hash(n + 1.0), f.x), mix(hash(n + 57.0), hash(n + 58.0), f.x), f.y);
}

float blend(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

// a rounded limb from a to b that is thinner at a than at b
float limb(vec2 q, vec2 a, vec2 b, float ra, float rb) {
    vec2 ab = b - a;
    float h = clamp(dot(q - a, ab) / dot(ab, ab), 0.0, 1.0);
    return length(q - a - ab * h) - mix(ra, rb, h);
}

// signed distance to one frond: a stem along x with club lobes that take turns left and right.
// size: stem length, reach: lobe length, fat: lobe thickness, lean: lobe angle
float frond(vec2 q, float size, float reach, float fat, float lean, float bend) {
    q.y -= bend * q.x * q.x / size;
    float step_x = size * 0.155;
    reach = min(reach, size * 0.27);                             // a limb never outgrows the three that are tested
    fat = min(fat, size * 0.065);
    float d = limb(q, vec2(0.0), vec2(size * 0.93, 0.0), fat * 0.62, fat * 0.45);
    float side = q.y < 0.0 ? -1.0 : 1.0;
    float shift = side < 0.0 ? 0.5 : 0.0;
    float near = floor((q.x - 0.30 * reach) / step_x - shift + 0.5);
    for (int i = -1; i <= 1; i++) {
        float k = clamp(near + float(i), 1.0, 5.0);
        float x = (k + shift) * step_x;
        float len = reach * (0.55 + 0.45 * sin(3.14159 * (x / size)));
        vec2 end = vec2(x + len * cos(lean), side * len * sin(lean));
        d = blend(d, limb(q, vec2(x, 0.0), end, fat * 0.34, fat), fat * 0.55);
    }
    return blend(d, limb(q, vec2(size * 0.84, 0.0), vec2(size * 1.02, 0.0), fat * 0.5, fat * 1.1), fat * 0.55);
}

void main() {
    float variant = floor(Variant + 0.5);
    float px = 1.0 / RENDERSIZE.y;
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    vec2 p = (isf_FragNormCoord - 0.5) * vec2(aspect, 1.0);
    float t = Beat;
    float hop = floor(t) + smoothstep(0.0, 1.0, fract(t)) * 0.7 + fract(t) * 0.3;
    float grain = noise(p * 190.0) - 0.5;

    // the wall behind: a few huge sheets of paper, slightly askew
    vec2 g = mat2(0.9986, 0.0523, -0.0523, 0.9986) * p
        + 0.006 * vec2(noise(p * 9.0), noise(p * 9.0 + 31.0));
    float sheet_x = floor((g.x + 0.031 * t * 0.25) / 0.62);
    float level = 0.060 + 0.020 * hash(sheet_x + 5.0);
    float hue = 0.55;
    level *= 1.0 + 0.10 * grain;
    vec3 light = vec3(level * (1.0 - hue), level * hue, 0.0);

    float spread = mix(0.80, 1.20, ParamB) * (1.0 + 0.22 * Drop) * (1.0 - 0.45 * Tension);
    float stretch = 1.0 + 0.055 * Kick + 0.14 * Drop;
    float reach = mix(0.15, 0.27, ParamA);
    float fat = mix(0.030, 0.052, ParamA) * (1.0 + 0.22 * Bass);

    // one great sun sheet behind them, rising and setting over 64 beats
    if (variant < 0.5 || (variant > 1.5 && variant < 2.5)) {
        vec2 sun = p - vec2(-0.30 * aspect, 0.17 + 0.05 * sin(t * TAU / 64.0));
        float a = atan(sun.y, sun.x) + t * TAU / 128.0;
        float d = length(sun) - 0.27 * (1.0 + 0.10 * Drop) * (0.93 + 0.07 * sqrt(abs(cos(a * 9.0)) + 0.02));
        light.rg *= 1.0 - 0.30 * exp(-max(d, 0.0) / 0.03);
        light = mix(light, vec3((0.25 + 0.08 * Energy) * (1.0 + 0.10 * grain) * (1.0 + 0.6 * sun.y), 0.0, 0.0),
                    smoothstep(px, -px, d));
    }

    for (int i = 0; i < 13; i++) {
        float n = float(i);
        float u = fract(n * 0.618 + 0.13);                       // neighbours in the fan are far apart in depth
        float sway = sin(t * TAU / 8.0 + n * 2.1) * 0.035 + sin(t * TAU / 32.0 + n) * 0.07;
        vec2 root = vec2((u - 0.5) * 0.35, -0.66);
        float angle = 1.5708 + (0.5 - u) * 2.45 * spread + sway;
        float size = (0.78 + 0.50 * hash(n + 1.0) + 0.14 * sin(3.14159 * u)) * stretch;
        float wide = 1.0;
        if (variant > 2.5) {
            root = vec2(0.10, -0.06);
            bool outer = i < 7;                                  // seven long ones, then six short, turning apart
            angle = (outer ? n * TAU / 7.0 + t * TAU / 128.0 : (n - 7.0) * TAU / 6.0 - t * TAU / 96.0 + 0.3) + sway;
            size = ((outer ? 0.98 : 0.56) + 0.14 * hash(n)) * stretch * mix(1.0, spread, 0.6);
            wide = outer ? 1.25 : 0.95;
        } else if (variant > 1.5) {
            float y = fract(n * 0.381 + hop * (0.011 + 0.005 * n / 13.0)) * 3.0 - 1.5;
            root = vec2((fract(n * 0.7693 + 0.05) - 0.5) * aspect, y - 0.35);
            angle = 1.5708 + (hash(n + 7.0) - 0.5) * 1.6 * spread + sway * 2.0;
            size = (0.66 + 0.48 * n / 13.0) * stretch;
            wide = 0.90 + 0.50 * n / 13.0;
        } else if (variant > 0.5) {
            float side = mod(n, 2.0) < 0.5 ? -1.0 : 1.0;
            root = vec2(side * (aspect * 0.5 + 0.04), -0.56);
            angle = 1.5708 + side * (0.10 + 1.30 * fract(n * 0.381)) * mix(1.0, spread, 0.5) + sway;
        }
        float bend = (hash(n + 2.0) - 0.5) * 0.45 + 0.10 * sin(t * TAU / 16.0 + n * 1.7);

        vec2 axis = vec2(cos(angle), sin(angle));
        vec2 rel = p - root;
        vec2 q = vec2(dot(rel, axis), dot(rel, vec2(-axis.y, axis.x)));
        float limit = (reach + fat) * wide + abs(bend) * size + 0.09;
        if (q.x < -limit || q.x > size + limit || abs(q.y) > limit) continue;
        if (abs(q.y - bend * q.x * q.x / size) > (reach + fat) * wide + 0.09) continue;
        // hand-cut edge
        vec2 cut = q + 0.009 * vec2(noise(q * 14.0 + n * 7.0) - 0.5, noise(q * 14.0 + n * 13.0) - 0.5);
        float lean = 0.95 - 0.10 * Snare + 0.20 * sin(n * 5.0) + 0.45 * Tension * 0.5;
        float d = frond(cut, size, reach * wide, fat * wide, lean, bend);
        if (d > 0.09) continue;
        float cover = smoothstep(px, -px, d);
        if (cover < 1.0) {                                       // the shadow shows only beside the paper
            vec2 drop = vec2(-0.020, 0.030) * (0.6 + n / 13.0);  // the lamp is up and to the left
            float shade = frond(cut + vec2(dot(drop, axis), dot(drop, vec2(-axis.y, axis.x))),
                                size, reach * wide, fat * wide, lean, bend);
            light.rg *= 1.0 - 0.36 * (1.0 - smoothstep(-0.012, 0.035, shade));
        }
        if (cover <= 0.0) continue;

        float which = mod(n, 4.0);
        float tint = mod(which, 2.0);                            // the dim ones take the second colour in the grade
        float bright = which < 0.5 ? 0.39 : which < 1.5 ? 0.31 : which < 2.5 ? 0.22 : 0.17;
        bright *= (0.76 + 0.28 * n / 12.0) * (0.86 + 0.28 * Energy);
        bright *= 0.80 + 0.34 * clamp(q.x / size, 0.0, 1.0);       // paper curls toward the lamp
        bright *= 1.0 + 0.13 * grain + 0.16 * (noise(vec2(q.x * 5.0, q.y * 22.0) + n) - 0.5);   // brushed gouache
        vec3 paper = vec3(bright * (1.0 - tint), bright * tint, exp(d / (0.002 + px)) * 0.05);
        light = mix(light, paper, cover);
    }

    if (variant > 2.5) {                                        // the heart of the burst
        vec2 heart = p - vec2(0.10, -0.06);
        float a = atan(heart.y, heart.x) - t * TAU / 64.0;
        for (int k = 0; k < 3; k++) {
            float n = float(k);
            float d = length(heart) - (0.21 - 0.065 * n) * (1.0 + 0.07 * Kick + 0.15 * Drop)
                * (0.88 + 0.12 * sqrt(abs(cos(a * 5.0 + n * 1.57)) + 0.02));
            light.rg *= 1.0 - 0.30 * exp(-max(d, 0.0) / 0.02);
            vec2 ring = k == 1 ? vec2(0.0, 0.17) : vec2(0.30 + 0.06 * n, 0.0);
            light = mix(light, vec3(ring * (1.0 + 0.10 * grain), 0.04 * n), smoothstep(px, -px, d));
        }
    }

    // seeds that fly up
    vec2 grid = (p + vec2(0.03 * sin(p.y * 4.0 + t * TAU / 16.0), -hop * 0.035)) * 8.0;
    vec2 id = floor(grid);
    float key = dot(id, vec2(1.0, 113.0));
    vec2 f = fract(grid) - 0.5 - 0.5 * (vec2(hash(key + 3.0), hash(key + 9.0)) - 0.5);
    float seed = smoothstep(8.0 * px, -8.0 * px, length(f) - 0.07 - 0.07 * hash(key + 5.0));
    seed *= step(0.935 - 0.08 * Drop, hash(key));
    float wink = Hat * step(0.5, hash(key + floor(t * 2.0)));
    light = mix(light, vec3(0.34, 0.10, 0.08 + 0.50 * wink), seed);

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
