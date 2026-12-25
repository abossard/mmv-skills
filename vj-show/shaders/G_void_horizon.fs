/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Void: one backlit body on a black horizon over dark water. Variant: 0 eclipse, 1 monolith, 2 arches, 3 gate. ParamA body size, ParamB horizon height. Beat: the light source orbits, water travels. Kick: corona brightness. Snare: horizon line length. Hat: glints on the water. Bass: ripple depth. Energy: corona reach. Tension: the body lifts. Drop: one shock ring leaves the body.",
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

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

float noise(float x) {
    float i = floor(x);
    return mix(hash(vec2(i, 3.0)), hash(vec2(i + 1.0, 3.0)), smoothstep(0.0, 1.0, x - i));
}

float stroke(float d, float width, float aa) { return 1.0 - smoothstep(width - aa, width + aa, abs(d)); }

float boxDistance(vec2 q, vec2 half_size) {
    vec2 d = abs(q) - half_size;
    return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
}

// Everything above the horizon; p.y = 0 is the horizon. The water calls it again with a bent p.
vec3 sky(vec2 p, float aa) {
    float shape = floor(Variant + 0.5);
    float radius = mix(0.13, 0.33, ParamA);
    float width = max(0.0016, 0.8 * aa);
    float breathe = sin(Beat * TAU / 16.0) * 0.008;
    float lift = smoothstep(0.0, 1.0, Tension);
    float height = shape < 0.5 ? 0.30 + 0.80 * lift : shape < 1.5 ? 0.85 + 0.55 * lift
                 : shape < 2.5 ? 0.10 + 0.55 * lift : 1.12 + 0.45 * lift;
    vec2 q = p - vec2(0.0, radius * height + breathe);
    float len = max(length(q), 1e-4);

    float d = len - radius;
    vec2 normal = q / len;
    if (shape > 0.5 && shape < 1.5) {
        vec2 half_size = radius * vec2(0.40, 1.15);
        d = boxDistance(q, half_size);
        normal = normalize(q / (half_size * half_size) + 1e-5);
    } else if (shape > 2.5) {
        d = abs(len - radius) - radius * 0.075;
    }

    // the hidden light source swings slowly behind the body
    float angle = TAU * 0.25 + 0.9 * sin(Beat * TAU / 64.0);
    vec2 sun = vec2(cos(angle), sin(angle));
    float facing = max(dot(normal, sun), 0.0);
    float lit = 0.10 + 0.90 * facing * facing * facing;

    float outside = smoothstep(-aa, aa, d);
    float reach = radius * (0.07 + 0.22 * Energy);
    float theta = atan(normal.y, normal.x);
    float rays = 0.55 + 0.9 * noise(theta * 17.0 + Beat * 0.11) * noise(theta * 41.0 - Beat * 0.07);
    float corona = exp(-max(d, 0.0) / (reach * rays)) * outside * lit * (0.42 + 0.45 * Kick);
    float rim = stroke(d, width, aa) * lit;

    vec3 light = vec3(rim * 0.95 + corona, corona * corona * 0.10, stroke(d, width, aa) * pow(facing, 40.0));

    if (shape > 1.5 && shape < 2.5) {
        for (int i = 1; i <= 4; i++) {
            float n = float(i);
            float a = angle + sin(Beat * TAU / 32.0 + n * 1.3) * 0.5 * n;
            float f = max(dot(q / len, vec2(cos(a), sin(a))), 0.0);
            float arc = stroke(len - radius * (1.0 + 0.30 * n), width * 0.7, aa) * f * f * f * f * (1.0 - 0.18 * n);
            light.r += arc * (mod(n, 2.0) < 0.5 ? 0.85 : 0.15);
            light.g += arc * (mod(n, 2.0) < 0.5 ? 0.10 : 0.85);
        }
    }

    float shock = stroke(len - radius * (1.05 + 2.6 * (1.0 - Drop)), width + 0.012 * (1.0 - Drop), aa + 0.004) * Drop;
    light += vec3(shock * 0.6, 0.0, shock * 0.7);

    // thin haze on the horizon, hidden by the body
    light.g += exp(-max(p.y, 0.0) * 16.0) * exp(-p.x * p.x * 2.5) * 0.16 * outside;
    return light * step(0.0, p.y);
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    float horizon = mix(0.24, 0.46, ParamB);
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - horizon);
    vec3 light = vec3(0.0);

    if (p.y >= 0.0) {
        light = sky(p, px);
    } else {
        float depth = clamp(-p.y / horizon, 0.0, 1.0);
        float travel = 0.16 / (0.05 - p.y);                     // perspective distance on the water
        float wave = sin(travel * 9.0 + p.x * 7.0 + Beat * TAU / 4.0) + sin(travel * 17.0 - p.x * 13.0 + Beat * TAU / 8.0);
        vec2 mirrored = vec2(p.x + wave * (0.0015 + 0.009 * Bass) * (0.3 + depth), -p.y * 0.85 + 0.003 * wave * depth);
        vec3 image = sky(mirrored, px * (1.5 + 5.0 * depth));

        // soft slivers that only ever move toward the viewer; they fade out where they would alias
        float phase = travel * 7.0 + Beat * 0.25;
        float blur = clamp(0.16 * 7.0 * px / ((0.05 - p.y) * (0.05 - p.y)), 0.02, 0.5);
        float sliver = smoothstep(0.5 - blur, 0.5 + blur, abs(fract(phase) - 0.5) * 2.0);
        sliver = mix(sliver, 0.5, smoothstep(0.2, 0.45, blur));
        float fade = (1.0 - depth) * (1.0 - depth * 0.3);
        float amount = (image.r + image.g + image.b) * (0.25 + 0.95 * sliver) * fade;
        light = vec3(amount * 0.45, amount * 0.90, 0.0);

        // tapered glints under the light source, warm with a white heart
        vec2 cell = vec2(p.x * 22.0 / (0.3 + depth), travel * 30.0);
        vec2 f = fract(cell) - 0.5;
        float seed = hash(floor(cell) + floor(Beat * 2.0) * 7.0);
        float column = exp(-p.x * p.x / (0.008 + 0.05 * depth));
        float glint = step(0.86, seed) * column * exp(-f.x * f.x * 28.0 - f.y * f.y * 90.0)
            * Hat * smoothstep(0.03, 0.15, depth) * (1.0 - depth * 0.7);
        light += vec3(glint * 0.9, 0.0, glint * glint * 0.7);
    }

    float reach = 0.22 + 0.55 * Snare;
    float along = exp(-pow(abs(p.x) / reach, 4.0));
    float line = stroke(p.y, max(0.0012, 0.7 * px), px) * along;
    light += vec3(line * 0.75, 0.0, line * exp(-p.x * p.x * 30.0) * 0.6);

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
