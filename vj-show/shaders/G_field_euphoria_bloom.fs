/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Field: flight into a flower larger than the screen, ring after ring of soft petals. Variant: 0 peony, 1 to 3 turning rose. ParamA petals in a ring, ParamB ruffle of the lips. Beat: the rings open out past the edges and turn. Kick: a swell runs through the petals. Snare: the lips light up white. Hat: pollen sparks at the heart. Bass: the petals reach farther in. Energy: heart light. Tension: the flower twists shut. Drop: it springs open.",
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

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    float variant = floor(Variant + 0.5);
    if (variant > 0.5) variant = 2.0;                                            // only the peony and the rose
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);
    p -= vec2(sin(Beat * TAU / 96.0) * 0.10, cos(Beat * TAU / 64.0) * 0.05);
    float r = max(length(p), 1e-4);
    float a = atan(p.y, p.x);

    float petals = floor(mix(4.0, 9.0, ParamA) + 0.5);
    float shrink = 0.73, reach = 0.27, sharp = 2.0, turn = 0.5, width = 0.66;
    if (variant > 0.5 && variant < 1.5) { petals = petals * 2.0 + 1.0; shrink = 0.77; reach = 0.24; sharp = 1.2; width = 0.62; }
    else if (variant > 1.5 && variant < 2.5) { petals = max(3.0, petals - 3.0); shrink = 0.78; reach = 0.22; sharp = 2.6; turn = 0.29; width = 0.80; }
    else if (variant > 2.5) { petals = max(3.0, floor(petals * 0.7)); shrink = 0.64; reach = 0.40; sharp = 1.6; width = 0.64; }

    float close = smoothstep(0.0, 1.0, Tension);
    float travel = (Beat + 0.12 * sin(Beat * TAU)) / 8.0 + 0.40 * Drop;          // a leap that settles
    float cycle = floor(travel);
    float phase = fract(travel);
    float step_ = fract(Beat);                                      // the swell starts and ends at rest
    float punch = 1.0 + 0.026 * sqrt(sqrt(Kick)) * sin(TAU * 0.5 * sqrt(step_)) * sin(r * 11.0 - 6.0 * step_);
    float rr = r / punch;
    float twist = close * 1.6 * log(rr + 0.05) + 0.12 * sin(Beat * TAU / 32.0 + rr * 4.0);
    reach *= 0.94 + 0.09 * Bass - 0.25 * close;

    float remaining = 1.0;                                          // coverage front to back: nearest petal first
    float above = 10.0;                                             // lip radius of the petals in front, at this angle
    vec3 light = vec3(0.0);
    for (int k = 0; k < 14; k++) {
        float radius = 1.55 * pow(shrink, float(k) - phase);
        if (rr < radius * (1.0 - reach * 1.3)) { above = radius * (1.0 - reach); continue; }
        float id = mod(float(k) + cycle, 200.0);
        float x = (a + twist + id * TAU * turn / petals + Beat * TAU / 256.0 * (mod(id, 2.0) * 2.0 - 1.0)) / TAU * petals;
        float cell = floor(x);
        x = fract(x) - 0.5;
        float side = step(0.0, sin(id * 2.4 + 0.5));                // which of the two pigments leads this ring
        // three neighbours, each wider than its place, so every petal lies on the next one
        for (int j = -1; j <= 1; j++) {
            float u = x - float(j);
            float lobe = max(1.0 - pow(abs(u) / width, sharp), -0.6);
            float ruffle = (ParamB * 0.085 * sin(u * 13.0 + id * 2.0 + Beat * TAU / 8.0)
                          + ParamB * 0.028 * sin(u * 37.0 - id)) * clamp(lobe, 0.0, 1.0);
            float lip = radius * (1.0 - reach * (lobe + ruffle));
            float cover = smoothstep(-px, px, rr - lip);
            if (cover > 0.0) {
                float depth = max(rr - lip, 0.0) / radius;          // 0 at the lip, grows toward the petal base
                float shade = 1.0 - 0.80 * exp(-max(above - rr, 0.0) / (radius * 0.09));
                float curl = 0.74 + 0.26 * sin(u * 2.8 + 1.2 * sin(id * 2.4 + mod(cell + float(j), petals) * 2.0) + Beat * TAU / 32.0);
                float fine = 1.0 - smoothstep(20.0, 60.0, petals * 12.0 * px / r);
                float vein = sin(u * 66.0 / (1.0 + depth * 2.5) + 3.0 * sin(depth * 6.0 + id));
                vein = 1.0 + 0.13 * fine * vein * smoothstep(0.02, 0.15, depth);
                float edge = exp(-(rr - lip) / (0.0025 + radius * 0.007));
                float blush = exp(-depth * 6.0);
                float body = (0.07 + 0.42 * blush) * curl * vein;
                float deep = smoothstep(0.04, 0.34, depth);
                float m = mix(0.04 + 0.92 * side, 0.96 - 0.92 * side, deep);
                vec3 petal = vec3(body * m, body * (1.0 - m), 0.0) * shade;
                petal += vec3(edge * 0.20 * side, edge * 0.20 * (1.0 - side), edge * (0.08 + 0.16 * Snare)) * shade * curl;
                petal.b += blush * blush * 0.05 * curl * shade;
                light += petal * remaining * cover;
                remaining *= 1.0 - cover;
                above = min(above, lip);
            }
            if (remaining <= 0.0) break;
        }
        if (remaining <= 0.0) break;
        above = radius * (1.0 - reach);
    }

    // the heart: light from the far end of the flower, with pollen
    float heart = exp(-r / (0.07 + 0.07 * Energy));
    light += vec3(0.25, 0.20, 0.10) * heart + vec3(0.22, 0.10, 0.0) * remaining;
    float spread = floor(log(r) * 16.0 - travel * 8.0);
    vec2 grain = vec2((a / TAU + 0.5) * 60.0, fract(log(r) * 16.0 - travel * 8.0));
    float seed = hash(vec2(floor(grain.x), mod(spread, 128.0)) + floor(Beat * 2.0 + 0.5) * 0.37);
    float dot_ = 1.0 - smoothstep(0.08, 0.45, length(vec2((fract(grain.x) - 0.5) * r * TAU / 60.0, (grain.y - 0.5) * r / 16.0)) / (r / 40.0));
    float pollen = step(0.86, seed) * dot_ * Hat * exp(-r / 0.22) * smoothstep(0.01, 0.05, r);
    light += vec3(0.3, 0.2, 0.9) * pollen;

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
