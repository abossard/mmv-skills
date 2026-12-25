/*{
  "ISFVSN": "2.0",
  "CREDIT": "mmv-skills",
  "DESCRIPTION": "Shard: the picture is carried by solid pieces. Variant: 0 block sculpture of unequal slabs, mirrored, 1 a few large slanted blades in black, 2 a cluster of large crystals in black, 3 square mosaic. ParamA piece size, ParamB gap between pieces. Beat: one group of pieces steps forward (full light); in variants 1 and 2 the set of pieces moves on every 4 beats. Kick: that group gets brighter. Snare: piece edge light. Tension: pieces drop out one by one. Drop: all pieces join into the whole picture.",
  "CATEGORIES": ["mask"],
  "INPUTS": [
    {"NAME": "inputImage", "TYPE": "image"},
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

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float fill(float d) { float aa = 0.8 / RENDERSIZE.y; return 1.0 - smoothstep(-aa, aa, d); }
float boxDistance(vec2 q, vec2 half_size) {
    vec2 d = abs(q) - half_size;
    return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
}

// x, y = centre, z, w = half size; right half only, the left half is its mirror
vec4 slab(int i) {
    if (i == 0) return vec4(0.000, 0.040, 0.170, 0.300);
    if (i == 1) return vec4(0.000, -0.350, 0.300, 0.075);
    if (i == 2) return vec4(0.260, 0.130, 0.080, 0.130);
    if (i == 3) return vec4(0.260, -0.120, 0.080, 0.110);
    if (i == 4) return vec4(0.430, 0.000, 0.075, 0.240);
    if (i == 5) return vec4(0.470, -0.340, 0.155, 0.075);
    if (i == 6) return vec4(0.600, 0.170, 0.085, 0.085);
    if (i == 7) return vec4(0.610, -0.090, 0.090, 0.160);
    if (i == 8) return vec4(0.190, 0.400, 0.150, 0.060);
    return vec4(0.750, 0.040, 0.045, 0.100);
}

void main() {
    float asp = RENDERSIZE.x / RENDERSIZE.y;
    vec2 uv = isf_FragNormCoord;
    vec2 p = (uv - 0.5) * vec2(asp, 1.0);
    float variant = floor(Variant + 0.5);
    float drop = smoothstep(0.0, 0.8, Drop);
    float gap = mix(0.002, 0.030, ParamB);
    float d = 1.0;
    float id = 0.0;                                           // 0..1, one value per piece
    float kept = 1.0;                                         // variants 1 and 2 show only some pieces
    float turn = floor(Beat / 4.0) * 0.618;

    if (variant < 0.5) {
        vec2 q = vec2(abs(p.x), p.y) / mix(0.80, 1.35, ParamA);
        for (int i = 0; i < 10; i++) {
            vec4 s = slab(i);
            float b = boxDistance(q - s.xy, s.zw - gap);
            if (b < d) { d = b; id = hash(vec2(float(i), 4.0)); }
        }
    } else if (variant < 1.5) {
        float pitch = mix(0.26, 0.54, ParamA);
        float x = (p.x - 0.45 * p.y) / pitch + 0.5;
        float column = floor(x);
        float y = p.y / 1.15 + 0.5 + 0.30 * (hash(vec2(column, 2.0)) - 0.5);
        id = hash(vec2(column, floor(y)));
        d = max((abs(fract(x) - 0.5) - 0.5) * pitch, (abs(fract(y) - 0.5) - 0.5) * 1.15) + 0.020 + 2.0 * gap;
        kept = step(0.2, fract((column + floor(Beat / 4.0)) / 3.0));      // two blades of three, moving on
    } else if (variant < 2.5) {
        float cell = mix(0.26, 0.54, ParamA);
        vec2 g = p / cell;
        vec2 base = floor(g);
        float first = 9.0;
        vec2 nearest = vec2(0.0);
        vec2 to_first = vec2(0.0);
        for (int y = -1; y <= 1; y++) {
            for (int x = -1; x <= 1; x++) {
                vec2 n = base + vec2(float(x), float(y));
                vec2 v = n + 0.15 + 0.7 * vec2(hash(n), hash(n + 19.0)) - g;
                if (dot(v, v) < first) { first = dot(v, v); nearest = n; to_first = v; }
            }
        }
        float edge = 9.0;
        for (int y = -1; y <= 1; y++) {
            for (int x = -1; x <= 1; x++) {
                vec2 n = base + vec2(float(x), float(y));
                vec2 v = n + 0.15 + 0.7 * vec2(hash(n), hash(n + 19.0)) - g;
                vec2 diff = v - to_first;
                if (dot(diff, diff) > 1.0e-4) edge = min(edge, dot(0.5 * (to_first + v), normalize(diff)));
            }
        }
        id = hash(nearest + 3.0);
        d = 0.010 + 1.6 * gap - edge * cell;
        // a cluster: pieces far from the middle are mostly black
        kept = step(fract(id * 9.7 + turn), 1.12 - 0.80 * length((nearest + 0.5) * cell * vec2(0.8, 1.2)));
    } else {
        float cell = mix(0.07, 0.22, ParamA);
        vec2 g = p / cell + 0.5;
        id = hash(floor(g) + 11.0);
        d = boxDistance((fract(g) - 0.5) * cell, vec2(0.5 * cell - gap));
    }

    // pieces leave as tension rises; the order is fixed by the piece itself
    float here = step(Tension * 0.92, fract(id * 7.31));
    float front = 1.0 - step(0.30, abs(fract(id * 3.17 + floor(Beat) * 0.25) - 0.5) * 2.0);
    float few = step(0.5, variant) * step(variant, 2.5);
    float level = mix(variant < 0.5 ? 0.82 : 0.72, 1.0, front) * (1.0 + 0.35 * Kick * front) + few * 0.28 * (Kick - 0.3);
    if (variant > 2.5) level *= step(0.14, fract(id * 5.7 + floor(Beat / 4.0) * 0.37));

    float matte = fill(d) * here * kept * level;
    vec3 light = IMG_NORM_PIXEL(inputImage, uv).rgb * mix(matte, 1.0, drop);
    float rim = 1.0 - smoothstep(0.0, max(0.0022, 1.5 / RENDERSIZE.y), abs(d));
    light.g += rim * here * kept * exp(-dot(p, p) * 2.5) * (0.07 * (1.0 - few) + 0.45 * Snare * front + 0.15 * Snare) * (1.0 - drop);
    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
