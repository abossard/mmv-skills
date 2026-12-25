/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Terrain: a land of survey points flying slowly toward the viewer, read by a scan front. Variant: 0 valley, 1 one mountain, 2 rolling swell, 3 rift. ParamA point density, ParamB camera height. Beat: the flight and one scan front per bar, near to far. Kick: the scan front. Snare: the high ground turns accent. Hat: single points flash white. Bass: the land rises. Energy: the trail behind the front and the point size. Tension: the land stays read behind the front, and rises. Drop: every point lights and one ring runs outward.",
  "CREDIT": "mmv-skills",
  "CATEGORIES": ["Generator", "terrain"],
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
// One row of points per depth step. Only the point nearest to the pixel's column is tested in each row,
// and its height is computed only when that column is close enough.

#define ROWS 48

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + 1.0), f.x), f.y);
}

// height of the land, 0 and up, at world x (across) and z (into depth)
float land(vec2 w, float variant) {
    float rough = noise(w * vec2(2.3, 1.9)) * 0.68 + noise(w * vec2(5.9, 4.7) + 5.0) * 0.32;
    if (variant < 0.5) return rough * smoothstep(0.12, 1.3, abs(w.x + 0.18 * sin(w.y * 1.3))) * (0.40 + 0.95 * rough) + rough * 0.04;
    if (variant < 1.5) {
        float away = exp(-w.x * w.x / 0.30);
        return rough * 0.10 + away * (0.42 + rough * rough * 0.9) * (0.72 + 0.28 * sin(w.y * 1.25));
    }
    if (variant < 2.5) return 0.20 + 0.16 * sin(w.y * 4.2 + w.x * 1.7) + 0.10 * sin(w.x * 3.9 - w.y * 2.1) + rough * 0.08;
    float rift = abs(w.x + 0.35 * sin(w.y * 1.1) - 0.10);
    return (0.42 + rough * 0.16) * smoothstep(0.10, 0.34, rift);
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    float eye = mix(0.55, 1.15, ParamB);
    float horizon = 0.10 + 0.10 * ParamB;
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5 - horizon);
    float variant = floor(Variant + 0.5);

    float column = mix(0.11, 0.055, ParamA);                    // point spacing in world units
    float row_step = 0.085;
    float near = 0.75;
    float travel = Beat * 0.11 / row_step;                      // rows per beat
    float part = fract(travel);
    float base_row = floor(travel);
    float rise = 0.62 * (1.0 + 0.55 * Bass + 0.25 * Tension);

    float front = mod(Beat, 4.0) / 4.0;                         // the scan: one pass per bar
    front = front * front * (1.6 - 0.6 * front);
    float ring = (1.0 - Drop) * 1.3;

    vec3 light = vec3(0.0);
    for (int i = 0; i < ROWS; i++) {
        float n = float(i) - part + 1.0;
        float z = near + n * row_step * (1.0 + n * 0.012);
        float x = p.x * z;
        float index = floor(x / column + 0.5);
        float screen_x = index * column / z;
        float radius = max(0.0064 / z, 0.9 * px);
        float dx = p.x - screen_x;
        if (abs(dx) > radius * 3.0) continue;
        float ground = -eye / z;
        if (p.y < ground - radius * 3.0 || p.y > ground + 2.3 * rise / z + radius * 3.0) continue;

        float id = float(i) + base_row;                         // the row's place in the world
        float wz = near + id * row_step;
        vec2 w = vec2(index * column, wz);
        float h = land(w, variant);
        float screen_y = (h * rise - eye) / z;
        float d = length(vec2(dx, p.y - screen_y));
        if (d > radius * 3.0) continue;

        float depth = float(i) / float(ROWS);
        float fade = (1.0 - depth * depth * 0.85) * smoothstep(0.0, 1.5, n);
        float behind = front - depth;
        float head = exp(-abs(behind) * 18.0);
        float trail = step(0.0, behind) * exp(-behind * (7.0 - 5.0 * Energy));
        float read = smoothstep(0.0, 0.10, Tension * 1.1 - depth);
        float wave = exp(-abs(depth - ring) * 14.0) * smoothstep(0.02, 0.2, Drop);
        float high = smoothstep(0.22, 0.75, h);
        float flash = step(0.965, hash(vec2(index, id) + floor(Beat * 4.0) * 1.3)) * Hat;

        float level = 0.30 + 0.40 * high + head * (0.55 + 0.55 * Kick) + trail * 0.40 + read * 0.30
            + Drop * 0.55 + wave * 0.7;
        float size = radius * (1.0 + 0.35 * Energy * Energy + head * (0.3 + 0.7 * Kick) + flash * 0.8 + wave * 0.5);
        float core = 1.0 - smoothstep(size - px * 0.7, size + px * 0.7, d);
        float halo = exp(-d / (size * 1.6)) * 0.28 * (head + wave + flash + Drop * 0.5);
        float main_light = (core * level + halo) * fade;
        float turned = clamp(Snare * high * 1.4, 0.0, 1.0);
        light += vec3(main_light * (1.0 - turned), main_light * turned * 1.1,
                      core * fade * (head * Kick * 0.6 + flash * 0.9 + wave * 0.4));
    }

    // the horizon stays
    float over = p.y - 0.035;
    float line = 1.0 - smoothstep(px * 0.2, px * 1.4, abs(over) - 0.0004);
    light.g += (line * (0.35 + 0.4 * Drop) + exp(-abs(over) * 30.0) * 0.05) * exp(-p.x * p.x * 3.0);

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
