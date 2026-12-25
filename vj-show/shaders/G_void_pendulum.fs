/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Void: hanging points of light on hairline strings. Variant: 0 pendulum wave seen down its rail, 1 two long loose strings, 2 fan of strings from one pin, 3 row of weights that draws a wave. ParamA swing width, ParamB rail height. Beat: the pendulums swing. Kick: a light pulse runs down every string. Snare: the rail lights. Hat: a few weights glint. Bass: the strings bend. Energy: halo size of the weights. Tension: the swing calms into one straight line and the strings fade. Drop: the strings light over their full length.",
  "CREDIT": "mmv-skills",
  "CATEGORIES": ["void"],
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

float sq(float x) { return x * x; }

float hash(float n) { return fract(sin(n * 91.3458) * 47453.5453); }

// One string from a to b with its weight. near is 1 for the closest string and falls with distance.
vec3 pendulum(vec2 p, vec2 a, vec2 b, float near, float id, float px) {
    vec2 ab = b - a;
    float len = max(length(ab), 1e-4);
    vec2 along = ab / len;
    float t = clamp(dot(p - a, along) / len, 0.0, 1.0);
    float bend = Bass * 0.035 * near * sin(Beat * TAU / 4.0 + id * 0.9);
    vec2 foot = a + ab * t + vec2(-along.y, along.x) * bend * sin(t * 3.14159);
    float d = length(p - foot);

    float width = max(0.0009 * (0.5 + near), 0.55 * px);
    float line = (1.0 - smoothstep(width - px, width + px, d));
    float calm = 1.0 - 0.7 * smoothstep(0.3, 1.0, Tension);
    float thread = line * (0.10 + 0.20 * t * t) * (0.45 + 0.75 * near) * calm + line * Drop * 0.65;

    float pulse = exp(-sq((t - (1.0 - Kick)) * 9.0)) * smoothstep(0.02, 0.2, Kick);
    float run = pulse * (line + 0.35 * exp(-d / 0.006));

    vec2 q = p - b;
    float r = length(q);
    float radius = 0.0045 + 0.011 * near;
    float ball = 1.0 - smoothstep(radius - px, radius + px, r);
    float halo = exp(-max(r - radius, 0.0) / (0.008 + 0.035 * Energy * near)) * (1.0 - ball);
    float gain = 0.40 + 0.65 * near;
    float chosen = step(0.72, hash(id + floor(Beat * 2.0) * 17.0));
    float star = (exp(-abs(q.y) / 0.0022) * exp(-abs(q.x) / 0.050) + exp(-abs(q.x) / 0.0022) * exp(-abs(q.y) / 0.030))
        * Hat * chosen;

    return vec3(thread * 0.85 + run + ball * gain + halo * 0.30 * gain,
                thread * 0.30 + halo * 0.20 * (1.0 - near) + ball * 0.15,
                ball * gain * 0.55 * near + run * 0.7 + star * 0.8);
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);
    float shape = floor(Variant + 0.5);
    float top = mix(0.27, 0.45, ParamB);
    float calm = 1.0 - smoothstep(0.25, 0.95, Tension);
    float swing = (0.25 + 0.75 * ParamA) * (0.08 + 0.92 * calm) * (1.0 + 0.25 * Drop);
    vec3 light = vec3(0.0);
    float rail = 0.0;

    if (shape < 0.5) {
        // pivots on a rail that runs away from the eye; each pendulum is a little faster than the one in front
        for (int i = 0; i < 17; i++) {
            float n = float(i);
            float z = 1.0 + n * 0.19;
            float angle = swing * 0.75 * sin(TAU * Beat * (8.0 + n * 0.5) / 64.0 + 0.6);
            vec3 pivot = vec3(0.30, top, z);
            vec3 weight = vec3(0.30 + 0.72 * sin(angle), top - 0.72 * cos(angle), z);
            vec2 eye = vec2(-0.46, -0.06);
            vec2 a = eye + (pivot.xy - eye) / z;
            vec2 b = eye + (weight.xy - eye) / z;
            light = max(light, pendulum(p, a, b, 1.0 / (z * z), n, px));
        }
        vec2 a = vec2(0.30, top);
        vec2 ab = (vec2(-0.46, -0.06) - a) * (1.0 - 1.0 / 4.04);
        float t = clamp(dot(p - a, ab) / dot(ab, ab), 0.0, 1.0);
        rail = (1.0 - smoothstep(0.0, px * 2.0, length(p - a - ab * t))) * (1.0 - 0.6 * t);
    } else if (shape < 1.5) {
        for (int i = 0; i < 2; i++) {
            float n = float(i);
            float side = n * 2.0 - 1.0;
            vec2 a = vec2(side * 0.22, 0.42);
            float angle = swing * 0.28 * sin(TAU * Beat / 16.0 + n * 2.1);
            vec2 b = a + vec2(sin(angle), -cos(angle)) * (0.52 + top * 0.55 - n * 0.16);
            float along = clamp((a.y - p.y) / (a.y - b.y), 0.0, 1.0);
            vec2 sag = vec2(sin(along * 3.14159) * (0.015 + 0.11 * Bass) * swing
                            * sin(TAU * Beat / 8.0 + n * 3.0 + along * 2.5), 0.0);
            light += pendulum(p - sag, a, b, 1.35 - 0.35 * n, n * 5.0, px);
        }
        rail = (1.0 - smoothstep(0.0, px * 2.0, abs(p.y - 0.42))) * step(abs(p.x), 0.34);
    } else if (shape < 2.5) {
        vec2 pin = vec2(0.0, top);
        for (int i = 0; i < 13; i++) {
            float n = float(i);
            float u = n / 12.0 - 0.5;
            float angle = u * (0.55 + 1.4 * swing) + 0.07 * swing * sin(TAU * Beat / 16.0 + n * 0.55);
            float len = 0.54 + 0.10 * cos(u * 6.0 + TAU * Beat / 32.0) * calm;
            vec2 b = pin + vec2(sin(angle), -cos(angle)) * len;
            light = max(light, pendulum(p, pin, b, 0.75 - abs(u), n, px));
        }
        rail = 1.0 - smoothstep(0.012 - px, 0.012 + px, length(p - pin));
    } else {
        for (int i = 0; i < 25; i++) {
            float n = float(i);
            float u = n / 24.0 - 0.5;
            float wave = sin(u * 7.0 + TAU * Beat / 16.0) * cos(u * 3.0 - TAU * Beat / 32.0);
            float len = top + 0.04 + 0.26 * wave * swing;
            float x = u * aspect * 0.82;
            float near = 0.62 + 0.38 * wave * swing;
            light = max(light, pendulum(p, vec2(x, top), vec2(x, top - len), near, n, px));
        }
        rail = (1.0 - smoothstep(0.0, px * 2.0, abs(p.y - top))) * step(abs(p.x), aspect * 0.43);
    }

    light += vec3(0.24 + 0.72 * Snare, 0.0, 0.55 * Snare * Snare) * rail;
    // the hit also throws a soft sheet of light down from the top of the frame
    light.r += Snare * 0.22 * exp(-abs(p.y - top) / 0.018) * exp(-pow(abs(p.x) / 0.55, 4.0));
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
