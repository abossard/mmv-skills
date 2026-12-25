/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Grid: a dark hall in one-point perspective, built from light strips over a black mirror floor, with one bright door at the far end. A wave of light walks from the door toward the viewer, one bay per beat. Variant: 0 colonnade, 1 floor bars, 2 arcade, 3 hanging rails. ParamA hall width, ParamB eye height. Beat: the wave walks. Kick: the far door. Snare: the lintel of the lit bay. Hat: floor lamps. Bass: the strips swell and the mirror floor ripples. Energy: the tail of the wave grows. Tension: bays switch on from the back and stay. Drop: all bays light, then leave one by one.",
  "CREDIT": "mmv-skills",
  "CATEGORIES": ["Generator", "grid"],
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

#define BAYS 10

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

float segment(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a, ba = b - a;
    return length(pa - ba * clamp(dot(pa, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0));
}

// The hall seen from the vanishing point: x, y in world units, z is depth.
vec3 hall(vec2 pixel, float px, bool mirror) {
    float variant = floor(Variant + 0.5);
    float wide = mix(0.46, 0.80, ParamA);
    float down = mix(0.22, 0.46, ParamB);                       // eye height over the floor
    float up = 0.74 - down;
    float ease = smoothstep(0.0, 0.3, fract(Beat));             // the step falls on the beat
    vec3 light = vec3(0.0);

    for (int i = 0; i < BAYS; i++) {
        float n = float(i);
        float z = 1.0 + n * 0.55;
        float back = float(BAYS - 1) - n;                       // 0 at the far end
        float behind = mod(floor(Beat) - back, float(BAYS));    // bays since the wave passed
        float tail = 1.45 - 1.15 * Energy;                      // energy: longer tail
        float wave = mix(exp(-mod(behind - 1.0, float(BAYS)) * tail), exp(-behind * tail), ease);
        float held = smoothstep(back / float(BAYS), (back + 1.0) / float(BAYS), Tension * 1.02);
        float burst = smoothstep(n / float(BAYS), n / float(BAYS) + 0.08, Drop * 1.05);
        float fog = 1.0 / (1.0 + 0.16 * n * n * 0.45);
        float level = (0.11 + 0.95 * wave + 0.62 * held + 0.80 * burst) * (0.35 + 0.65 * fog);
        float thick = max(0.013 * (1.0 + 1.3 * Bass) / z, 0.55 * px);
        float soft = min(0.010 / z / px, 1.0) * 0.4 + 0.6;
        vec2 p = pixel;
        if (mirror) {                                            // the same bay, seen in the floor
            if (pixel.y > -down / z) continue;
            p.y = -2.0 * down / z - pixel.y;
        }

        for (int s = 0; s < 2; s++) {
            float side = s == 0 ? -1.0 : 1.0;
            float d = 1e3, lintel = 1e3;
            if (variant < 0.5) {                                // columns, floor to ceiling
                d = segment(p, vec2(side * wide, -down) / z, vec2(side * wide, up) / z);
                lintel = segment(p, vec2(side * wide, up) / z, vec2(side * wide * 0.18, up) / z);
            } else if (variant < 1.5) {                         // long bars lying in the floor
                for (int lane = 0; lane < 3; lane++) {
                    float x = side * wide * (0.16 + 0.42 * float(lane));
                    d = min(d, segment(p, vec2(x, -down) / z, vec2(x, -down) / (z + 0.36)));
                }
                lintel = segment(p, vec2(side * wide * 0.55, up) / z, vec2(side * wide * 0.55, up) / (z + 0.36));
                thick = max(0.010 * (1.0 + 1.3 * Bass) / z, 0.55 * px);
            } else if (variant < 2.5) {                         // arcade: a post and a quarter arch
                float spring = up - wide * 0.55;
                d = segment(p, vec2(side * wide, -down) / z, vec2(side * wide, spring) / z);
                vec2 q = p * z - vec2(side * wide * 0.45, spring);
                float ring = abs(length(q) - wide * 0.55) / z;
                lintel = q.x * side >= 0.0 && q.y >= 0.0 ? ring
                       : length(q - (q.y > q.x * side ? vec2(0.0, wide * 0.55) : vec2(side * wide * 0.55, 0.0))) / z;
                d = min(d, lintel);
            } else {                                            // slanted rails hung from the ceiling
                vec2 high = vec2(side * wide * 1.05, up) / z;
                vec2 low = vec2(side * wide * 0.34, up * 0.15 - down * 0.2) / (z + 0.18);
                d = segment(p, high, low);
                lintel = segment(p, vec2(side * wide * 0.34, -down) / z, vec2(side * wide * 0.34, -down + 0.07) / z);
            }
            float core = 1.0 - smoothstep(thick * 0.6 - px * 0.6, thick * 0.6 + px * 0.6, d);
            float glow = exp(-d * z * 26.0) * (0.10 + 0.22 * Energy);
            float own = (core * soft + glow * (wave + burst + 0.15)) * level;
            light.r += own * 0.90;
            light.b += core * wave * wave * 0.30;
            float top = 1.0 - smoothstep(thick * 0.4 - px * 0.6, thick * 0.4 + px * 0.6, lintel);
            light.g += (top + exp(-lintel * z * 30.0) * 0.25) * (0.05 + wave * (0.25 + 0.75 * Snare) + 0.45 * Snare + 0.3 * burst) * fog;
        }
    }
    return light;
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    float down = mix(0.22, 0.46, ParamB);
    float wide = mix(0.46, 0.80, ParamA);
    float horizon = 0.12 + 0.62 * down;
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - horizon);
    float far = 1.0 + float(BAYS) * 0.55;
    float floor_y = -down / far;

    vec3 light = hall(p, px, false);

    // the black mirror floor
    if (p.y < floor_y) {
        float depth = clamp((floor_y - p.y) / down, 0.0, 1.0);
        float ripple = sin(0.45 / (0.04 - p.y) - Beat * 1.5708) * (0.001 + 0.010 * Bass) * (0.3 + depth);
        light += hall(p + vec2(ripple, 0.0), px * 2.0, true) * 0.28 * (1.0 - 0.6 * depth);

        // floor lamps in two rows: the hat switches single ones on
        for (int i = 0; i < BAYS; i++) {
            float z = 1.28 + float(i) * 0.55;
            vec2 q = vec2(abs(p.x) - wide * 0.72 / z, p.y + down / z);
            float on = step(0.35, hash(vec2(float(i), sign(p.x) + floor(Beat * 2.0) * 3.0)));
            float lamp = 1.0 - smoothstep(0.014 / z, 0.014 / z + px * 1.5, length(q * vec2(1.0, 2.0)));
            light.b += lamp * on * Hat * 0.95;
            light.r += lamp * 0.22 + exp(-length(q) * 45.0 * z) * on * Hat * 0.5;
        }
    }

    // the door at the far end: the still anchor
    vec2 door = vec2(wide * 0.16, 0.19) / far * 2.4;
    vec2 q = abs(p - vec2(0.0, floor_y + door.y)) - door;
    float box = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0);
    float rim = 1.0 - smoothstep(0.0, px * 1.6, abs(box) - 0.0008);
    float inside = 1.0 - smoothstep(-px, px, box);
    float shine = 0.16 + 0.75 * Kick + 0.5 * Drop;
    light = light * (1.0 - inside);
    light.r += rim * 0.8 + inside * shine * 0.75 + exp(-max(box, 0.0) * 14.0) * (1.0 - inside) * (0.05 + 0.16 * Energy) * (0.4 + Kick);
    light.b += inside * Kick * Kick * 0.55;

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
