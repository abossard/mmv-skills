/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Terrain: layers of black land with a thin backlit crest each, deep into haze. Variant: 0 four dune layers under one low disc in the centre, 1 six ranges of peaks under a small high disc on the left, 2 five rows of pine forest against a horizon glow, no disc, 3 three mesa layers before a giant disc on the right. ParamA disc size, ParamB horizon height. Beat: the layers slide with parallax, the disc sinks over 64 beats. Kick: the disc halo. Snare: one wide shaft of light from the disc. Hat: motes over the land. Bass: haze rises between the layers. Energy: crest reach. Tension: the disc climbs and grows. Drop: all crests burn and one ring leaves the disc.",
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

#define TAU 6.2831853
#define LAYERS 6

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

float noise(float x, float seed) {
    float i = floor(x);
    return mix(hash(vec2(i, seed)), hash(vec2(i + 1.0, seed)), smoothstep(0.0, 1.0, x - i));
}

// ridge height of one layer, about -0.5 to 0.5
float ridge(float x, float seed, float variant) {
    float big = noise(x * 2.1, seed), mid = noise(x * 5.3 + 11.0, seed + 7.0);
    if (variant < 0.5) return big * 0.85 + mid * 0.15 - 0.5;
    if (variant < 1.5) {
        float sharp = 1.0 - abs(2.0 * noise(x * 4.0, seed + 3.0) - 1.0);
        return big * 0.45 + sharp * 0.45 + noise(x * 19.0, seed + 5.0) * 0.10 - 0.55;
    }
    if (variant < 2.5) {                                        // firs: two offset rows with jagged branches
        float trees = 0.0;
        for (int k = 0; k < 2; k++) {
            float u = x * 17.0 + float(k) * 0.47;
            float cell = floor(u);
            float tall = hash(vec2(cell, seed + float(k)));
            float t = max(1.0 - abs(fract(u) - 0.5) * 2.4, 0.0);
            trees = max(trees, tall * (t + 0.09 * fract(-t * 5.0) * step(0.001, t)));
        }
        return big * 0.45 + trees * 0.42 - 0.50;
    }
    float step_value = big * 3.0 + mid * 0.8;                   // flat tops with steep walls
    return (floor(step_value) + smoothstep(0.82, 0.96, fract(step_value))) * 0.38 + noise(x * 41.0, seed) * 0.02 - 0.65;
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);
    float variant = floor(Variant + 0.5);
    // each variant is its own picture: place and size of the disc, horizon and layer count
    bool dunes = variant < 0.5, peaks = !dunes && variant < 1.5, forest = !dunes && !peaks && variant < 2.5;
    float bare = forest ? 1.0 : 0.0;                                // no disc: only the light behind the trees
    float layers = dunes ? 4.0 : peaks ? 6.0 : forest ? 5.0 : 3.0;
    float side = dunes || forest ? 0.0 : peaks ? -0.25 : 0.21;
    float grown = dunes ? 1.0 : peaks ? 0.52 : forest ? 1.0 : 1.95;
    float horizon = mix(-0.16, 0.06, ParamB) + (dunes ? 0.0 : peaks ? 0.02 : forest ? -0.03 : -0.02);

    // the disc: sinks slowly over 64 beats, comes back, climbs with tension
    float sink = 0.5 - 0.5 * cos(Beat * TAU / 128.0);
    float radius = mix(0.085, 0.19, ParamA) * (1.0 + 0.35 * Tension) * grown;
    vec2 sun = vec2(side * aspect, horizon + (peaks ? 0.33 : dunes ? 0.20 : forest ? 0.02 : 0.12)
        - 0.11 * sink + 0.17 * Tension * Tension);
    vec2 q = p - sun;
    float len = max(length(q), 1e-4);
    float outside = len - radius;

    // sky: a clean disc that dissolves downward, a thin ring around it, one wide shaft
    float disc = 1.0 - smoothstep(-px, px, outside);
    float vertical = clamp(q.y / radius * 0.5 + 0.5, 0.0, 1.0);

    float halo = exp(-max(outside, 0.0) * (11.0 - 5.0 * Kick)) * (0.11 + 0.30 * Kick);
    float rim = 1.0 - smoothstep(px * 0.3, px * 1.6, abs(outside - 0.035 - 0.012 * Kick) - 0.0005);

    float which = floor(Beat / 2.0);
    float aim = 1.5708 + (hash(vec2(which, 9.0)) - 0.5) * 2.4;
    float turn = atan(q.y, q.x) - aim;
    float streak = 0.65 + 0.35 * noise(atan(q.y, q.x) * 23.0, 4.0);
    float shaft = exp(-turn * turn / 0.035) * streak * exp(-max(outside, 0.0) * 3.0) * smoothstep(0.035, 0.11, outside) * Snare;

    disc *= 1.0 - bare;
    rim *= 1.0 - bare;
    float glow = exp(-abs(p.y - sun.y - 0.05) * 11.0) * exp(-p.x * p.x * 1.1) * (0.16 + 0.34 * Kick) * bare;
    halo = mix(halo, glow, bare);

    vec3 light = vec3(0.0);
    light.r = disc * (0.06 + 0.78 * pow(vertical, 1.6) + 0.22 * Kick) + halo * (1.0 - disc) + rim * (0.20 + 0.55 * Kick);
    light.g = disc * (1.0 - vertical) * 0.12 + shaft * 0.85;
    light.b = disc * pow(vertical, 5.0) * 0.45 * Kick;

    float ring = abs(len - radius - 0.02 - 0.85 * (1.0 - Drop));
    float shock = (1.0 - smoothstep(0.0, 0.004 + 0.02 * (1.0 - Drop), ring)) * Drop;
    light.r += shock * 0.7;
    light.b += shock * 0.5;

    // the land, far to near; each layer covers what is behind it
    for (int i = 0; i < LAYERS; i++) {
        if (float(i) >= layers) break;
        float far = 1.0 - float(i) / (layers - 1.0);            // 1 at the back
        float near = 1.0 - far;
        float scale = 1.0 - 0.55 * near;
        float x = p.x * scale + Beat * (0.0035 + 0.016 * near * near) + float(i) * 3.7;
        float base = horizon + 0.04 - near * near * 0.30 - near * 0.09;
        float amp = 0.17 + 0.10 * near;
        float from_sun = p.x - 0.6 * sun.x;
        float walls = from_sun * from_sun * (0.16 + 0.10 * far);           // the land rises to the sides and frames the disc
        float y = base + ridge(x, float(i) * 13.0 + 1.0, variant) * amp + walls;
        float d = p.y - y;

        // haze lies in front of everything that is farther than this layer
        float mist = exp(-max(d, 0.0) / (0.018 + 0.060 * Bass)) * step(0.0, d) * exp(-from_sun * from_sun * 2.6);
        light.r += mist * (0.015 + 0.060 * Bass) * (0.4 + far);
        light.g += mist * (0.020 + 0.090 * Bass) * far;

        float cover = 1.0 - smoothstep(-px, px, d);
        if (cover > 0.0) {
            float toward = exp(-pow(p.x - sun.x, 2.0) / (0.09 + 0.30 * near)) * 0.80 + 0.20;    // backlit: brightest under the disc
            float depth = max(-d, 0.0);
            float crest = 1.0 - smoothstep(0.0, max(0.0028, 1.8 * px), depth);
            float fade = exp(-depth / (0.016 + 0.014 * Energy + 0.022 * Drop));
            float level = (0.50 + 0.45 * far) * toward + 0.18 * Drop;
            float body = far * far * (0.075 + 0.02 * Drop) * toward;  // air: the farthest land is the palest
            vec3 land = vec3(crest * level * (0.95 - 0.35 * far * far) + fade * level * 0.16 + body,
                             fade * level * (0.03 + 0.20 * far) + body * 0.8,
                             crest * level * (0.35 * Drop));
            light = mix(light, land, cover);
        }
    }

    // motes in the air
    vec2 drift = p * 19.0 + vec2(Beat * 0.06, -Beat * 0.11);
    vec2 cell = fract(drift) - 0.5;
    float seed = hash(floor(drift));
    cell += (vec2(hash(floor(drift) + 3.0), hash(floor(drift) + 5.0)) - 0.5) * 0.6;
    float mote = step(0.82, seed) * exp(-dot(cell, cell) * 75.0);
    float wink = step(0.45, hash(floor(drift) + floor(Beat * 2.0) * 1.9));
    float air = smoothstep(horizon - 0.14, horizon, p.y) * exp(-p.x * p.x * 1.4) * smoothstep(0.42, 0.2, p.y);
    light.b += mote * air * (0.015 + Hat * wink * 1.3);
    light.r += mote * air * 0.03;

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
