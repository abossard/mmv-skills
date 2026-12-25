/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Terrain: a mountain made only of bright ridge lines on black, each ridge hiding the ones behind it, travelling slowly toward the viewer. Variant: 0 massif, 1 valley between two walls, 2 one summit, 3 long range. ParamA number of ridges, ParamB camera height. Beat: the land travels. Kick: one pulse of light runs from the front ridge to the back. Snare: the crests turn accent. Hat: sparks on the crests. Bass: the peaks rise. Energy: line width and glow under the ridges. Tension: the peaks grow and light up from the back. Drop: every ridge burns, then they fall away from the front.",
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
// Ridges are walked front to back; the first one that covers the pixel ends the walk.

#define RIDGES 44

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + 1.0), f.x), f.y);
}

// where the mountains stand, x across in screen heights
float shape_of(float x, float variant) {
    if (variant < 0.5) return exp(-x * x / 0.09);
    if (variant < 1.5) return 1.05 * exp(-(abs(x) - 0.46) * (abs(x) - 0.46) / 0.030);
    if (variant < 2.5) return 1.5 * exp(-abs(x) / 0.11);
    return 0.55 + 0.30 * sin(x * 3.1 + 1.0);
}

// the land under a ridge: z is the ridge's place in the world
float land(float x, float z, float envelope) {
    float rough = noise(vec2(x * 7.0, z * 0.23)) * 0.66 + noise(vec2(x * 17.0 + 9.0, z * 0.41)) * 0.25
        + noise(vec2(x * 45.0, z * 0.9)) * 0.09;
    return envelope * rough * rough * 1.7 + 0.008 * noise(vec2(x * 30.0, z * 1.7));
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);
    float variant = floor(Variant + 0.5);

    float count = floor(mix(24.0, 44.0, ParamA) + 0.5);
    float travel = Beat * 0.45;                                 // ridges per beat
    float part = fract(travel);
    float rows = floor(travel);
    float spread = mix(0.40, 0.66, ParamB);
    float tall = 0.25 * (1.0 + 0.45 * Bass + 0.55 * Tension * Tension);
    float runner = smoothstep(0.0, 1.0, fract(Beat)) * count;   // the kick pulse

    vec3 light = vec3(0.0);
    for (int i = 0; i < RIDGES; i++) {
        float n = float(i) - part;                              // 0 is the front, it sinks out of view
        if (n > count - 1.0) break;
        float far = clamp(n / count, 0.0, 1.0);
        float shrink = 1.0 - 0.45 * far;
        float x = p.x / shrink;
        float y0 = -0.37 + spread * (far * 1.45 - far * far * 0.52);
        float half_width = min(0.74, aspect * 0.46);
        float side = smoothstep(half_width, half_width * 0.55, abs(x));
        if (side <= 0.0) continue;
        float z = float(i) + rows;
        float envelope = shape_of(x, variant);
        float over = p.y - y0;
        if (over > (envelope * 1.7 + 0.008) * tall * shrink + 0.012) continue;      // higher than it can ever be
        float h = land(x, z, envelope) * tall * shrink;
        float d = over - h;
        if (d > 0.012) continue;                                // above this ridge: look further back

        float e = 0.004;
        float slope = d < -0.012 ? 0.0 : (land(x + e, z, shape_of(x + e, variant)) * tall - h / shrink) / e;
        float dist = abs(d) / sqrt(1.0 + slope * slope);
        float width = max(0.0018 * (1.0 - 0.4 * far), 0.55 * px);

        float ends = side * smoothstep(0.0, 1.5, n + 1.0) * (1.0 - smoothstep(count - 5.0, count - 1.0, n));
        float crest = smoothstep(0.035, 0.16, h);
        float pulse = exp(-abs(n - runner) * 0.45) * Kick;
        float build = smoothstep(0.0, 0.2, Tension * 1.2 - (1.0 - far));
        float burst = smoothstep(0.0, 0.12, Drop * 1.15 - (1.0 - far));
        width *= 1.0 + 1.6 * pulse + 0.8 * Energy * Energy;
        float line = 1.0 - smoothstep(width - px * 0.6, width + px * 0.6, dist);
        float level = (0.48 + 0.45 * crest + 0.20 * build + 0.38 * burst) * (1.0 - 0.35 * far);

        float glow = d < 0.0 ? exp(d * 45.0) * (0.12 + 0.30 * Energy) * (crest + 0.8 * burst) : 0.0;
        float main_light = (line * (level + pulse) + glow * level) * ends;
        float turned = clamp(Snare * smoothstep(0.02, 0.10, h) * 1.3, 0.0, 1.0);
        light.r = main_light * (1.0 - turned);
        light.g = main_light * turned * 1.1;
        light.b = line * ends * (pulse * 0.45 + burst * crest * 0.4);

        // hat: sparks sitting on the crests
        float cell = floor(x * 40.0);
        float spark = step(0.78, hash(vec2(cell, z + floor(Beat * 4.0) * 7.0))) * smoothstep(0.01, 0.08, h);
        float along = (fract(x * 40.0) - 0.5) / 40.0 * shrink;
        light.b += spark * Hat * ends * exp(-(along * along + d * d) / 0.000045);

        if (d < 0.0) break;                                     // inside this ridge: it hides the rest
    }

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
