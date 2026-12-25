/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Field: colossal faceted masses with jagged jaws crush toward a hot seam, in three depths. Variant: 0 from above and below, 1 on the slant, mirrored, 2 on the slant, 3 one wedge driven down into the other mass. ParamA facet size, ParamB length of the teeth. Beat: the jaws grind along, the light turns. Kick: the near jaws bite. Snare: hot cracks run up from the edge. Hat: sparks in the seam. Bass: the seam burns wider. Energy: relief. Tension: the jaws close. Drop: they are thrown apart.",
  "CREDIT": "mmv-skills",
  "CATEGORIES": ["field"],
  "INPUTS": [
    {"NAME": "Beat", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 100000},
    {"NAME": "Kick", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Snare", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Hat", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Bass", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Energy", "TYPE": "float", "DEFAULT": 0.5, "MIN": 0, "MAX": 1},
    {"NAME": "Tension", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "Drop", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 1},
    {"NAME": "ParamA", "TYPE": "float", "DEFAULT": 0.5, "MIN": 0, "MAX": 1},
    {"NAME": "ParamB", "TYPE": "float", "DEFAULT": 0.5, "MIN": 0, "MAX": 1},
    {"NAME": "Variant", "TYPE": "float", "DEFAULT": 0, "MIN": 0, "MAX": 3}
  ]
}*/

// Output is three light amounts: r main, g accent, b white. All lengths are in screen heights.

#define TAU 6.2831853

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0)), f.x), f.y);
}

// teeth: how far the edge of a jaw reaches toward the seam at place s
float teeth(float s, float seed) {
    float k = floor(s), f = fract(s);
    float apex = 0.15 + 0.70 * hash(vec2(k, seed));
    float tooth = f < apex ? f / apex : (1.0 - f) / (1.0 - apex);
    return tooth * sqrt(tooth) * (0.20 + 0.80 * hash(vec2(k, seed + 5.0)));
}

// cut crystal: one flat face for each cell. x: tilt toward the light, y: distance to the nearest crease
vec2 crystal(vec2 q, vec2 sun, out float id) {
    vec2 cell = floor(q), f = fract(q);
    float first = 8.0, second = 8.0;
    vec2 best = vec2(0.0), offset = vec2(0.0);
    for (int y = -1; y <= 1; y++) {
        for (int x = -1; x <= 1; x++) {
            vec2 g = vec2(float(x), float(y));
            float h = hash(cell + g);
            vec2 r = g + vec2(h, fract(h * 57.31)) - f;
            float d = dot(r, r);
            if (d < first) { second = first; first = d; best = cell + g; offset = r; }
            else if (d < second) second = d;
        }
    }
    id = hash(best + 3.7);
    vec2 tilt = vec2(hash(best + 11.0), hash(best + 23.0)) - 0.5;
    return vec2(dot(tilt, sun) * 1.9 - dot(offset, tilt) * 0.55, sqrt(second) - sqrt(first));
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = (isf_FragNormCoord - 0.5) * vec2(aspect, 1.0);
    float variant = floor(Variant + 0.5);
    if (variant > 0.5 && variant < 1.5) { variant = 2.0; p.x = -p.x; }

    vec2 sun = vec2(cos(1.9 + 0.9 * sin(Beat * TAU / 32.0)), sin(1.9 + 0.9 * sin(Beat * TAU / 32.0)));

    // s: place along the seam, g: distance from it, side: which jaw
    float s, g, side;
    if (variant > 2.5) {
        float point = 0.16 * sin(Beat * TAU / 64.0);
        float t = p.y - 0.52 * abs(p.x - point) + 0.20 - 0.04 * sin(Beat * TAU / 16.0);
        s = (p.x - point) * 1.13;
        side = step(0.0, t);
        g = abs(t) * 0.89;
    } else {
        float a = variant < 0.5 ? 0.10 : variant < 1.5 ? 1.64 : 0.62;
        a += 0.05 * sin(Beat * TAU / 48.0);
        float t = dot(p, vec2(-sin(a), cos(a)));
        s = dot(p, vec2(cos(a), sin(a)));
        side = step(0.0, t);
        g = abs(t);
    }

    float wobble = noise(vec2(s * 2.0, Beat * 0.15));
    float burn = exp(-g / (0.055 + 0.075 * Bass + 0.11 * Drop + 0.02 * wobble));
    float flow = noise(vec2(s * 3.0 - Beat * 0.20, g * 9.0)) + 0.5 * noise(vec2(s * 9.0 + Beat * 0.27, g * 24.0));
    vec2 light = vec2(0.06 + 0.10 * burn, (0.20 + 0.78 * burn) * (0.45 + 0.55 * flow) * (0.35 + 0.65 * burn));

    for (int i = 0; i < 3; i++) {
        float n = float(i);
        float near = n * 0.5;
        float spacing = 0.34 + 0.13 * n;
        float march = (mod(n, 2.0) < 0.5 ? 1.0 : -1.0) * Beat / (48.0 - 12.0 * n);
        float along = s / spacing + march + side * 17.3 + n * 5.1;
        float base = 0.050 + 0.140 * n + 0.012 * sin(Beat * TAU / 8.0 + n * 2.0)
                   - (0.035 + 0.040 * n) * Tension + (0.10 + 0.07 * n) * Drop - (i == 2 ? 0.065 * Kick : 0.0);
        float length_of = mix(0.12, 0.46, ParamB) * (0.55 + 0.45 * near);
        float edge = base - length_of * teeth(along, side * 9.0 + n * 3.0 + 1.0) + 0.30 * length_of
                   + 0.012 * teeth(along * 4.0, n + 40.0);
        float inside = g - edge;                  // positive inside the mass

        float soft = px * (1.2 + 7.0 * (1.0 - near) * (1.0 - near));
        float cover = smoothstep(-soft, soft, inside);
        // it hides the seam and casts a shadow toward it
        light *= 1.0 - (0.45 + 0.30 * near) * exp(-max(-inside, 0.0) / (0.018 + 0.050 * near)) * (1.0 - cover);
        if (cover <= 0.0) continue;

        // facets drawn out along the thrust
        float size = mix(0.13, 0.30, ParamA) * (0.75 + 0.45 * near);
        vec2 q = vec2(s / size + march * 0.7, inside / (size * 2.3));
        q += vec2(q.y * (0.55 - 1.1 * side), 0.0) + vec2(n * 31.0 + side * 57.0, 0.0);
        float id;
        vec2 face = crystal(q, sun, id);

        float lit = clamp(0.46 + face.x, 0.0, 1.0);
        float tone = (0.11 + 0.60 * lit * lit) * (0.34 + 0.66 * near) * (0.72 + 0.40 * Energy);
        tone *= 0.62 + 0.75 * exp(-max(inside, 0.0) / 0.30);
        float grain = noise(vec2(q.x * 46.0 + q.y * 9.0, q.y * 7.0)) - 0.5;
        float vein = noise(q * vec2(7.0, 4.0)) - 0.5;
        tone *= 1.0 + 0.20 * grain + 0.34 * vein;

        vec2 mass = vec2(tone, 0.0);
        float crease = 1.0 - smoothstep(0.0, 0.022 + 2.0 * px / size, face.y);
        mass.x *= 1.0 + crease * (lit - 0.35) * 0.9;

        // the hot edge and the heat that soaks in from it
        float heat = exp(-max(inside, 0.0) / (0.018 + 0.030 * Bass)) * (0.30 + 0.70 * near);
        mass = mix(mass, vec2(0.10, 0.80), heat * 0.75);
        mass.y += exp(-abs(inside - 0.004) / 0.0028) * (0.35 + 0.65 * near);

        // Snare: cracks run up the creases from the edge
        float crack = (1.0 - smoothstep(0.012, 0.030 + 2.5 * px / size, face.y))
                    * exp(-max(inside, 0.0) / (0.015 + 0.42 * Snare)) * Snare * (0.3 + 0.7 * near) * step(0.35, id);
        mass = mix(mass, vec2(0.15, 1.0), clamp(crack * 1.4, 0.0, 1.0));

        light = mix(light, mass, cover);
    }

    // sparks in the seam
    float cell = s * 34.0;
    float h = hash(vec2(floor(cell), floor(Beat * 2.0)));
    float rise = (hash(vec2(floor(cell), 9.0)) - 0.5) * (0.10 + 0.22 * fract(Beat * 2.0));
    float spark = step(0.74, h) * exp(-pow((fract(cell) - 0.5) / 0.10, 2.0) - pow((g - abs(rise)) / 0.012, 2.0)) * Hat;
    light.y += spark * 0.8;

    // only a drop shows the white heat
    float white = 0.45 * Drop * exp(-g / 0.030) * (0.3 + 0.4 * flow) + spark * 0.6;

    light *= 1.0 + 0.13 * (noise(p * 230.0) - 0.5);
    gl_FragColor = vec4(clamp(vec3(light, white), 0.0, 1.0), 1.0);
}
