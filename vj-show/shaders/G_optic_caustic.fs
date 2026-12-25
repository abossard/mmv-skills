/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Optic: straight rays whose crossings draw a curve of light. Variant: 0 round mirror with one heart-shaped caustic, 1 round mirror with a threefold caustic, 2 a tilted bundle that folds into a leaning comet of light, 3 a sideways cusp where a fan of rays crosses itself. Variants 2 and 3 show only the bent rays. ParamA number of rays, ParamB size. Beat: the light source turns and the focus moves. Kick: the focus flares. Snare: every sixth ray lights, a new set on each hit. Hat: photons run along the rays. Bass: the aim of the rays spreads. Energy: glow along the rays. Tension: the rays go out one by one. Drop: all rays return and burn, and the round mirror of variants 0 and 1 lights.",
  "CREDIT": "mmv-skills",
  "CATEGORIES": ["optic"],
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

// distance to the segment a-b and, in t, the place of the nearest point on it
float segment(vec2 p, vec2 a, vec2 b, out float t) {
    vec2 ab = b - a;
    t = clamp(dot(p - a, ab) / max(dot(ab, ab), 1e-6), 0.0, 1.0);
    return length(p - a - ab * t);
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);
    float shape = floor(Variant + 0.5);
    float size = mix(0.34, 0.46, ParamB);
    float count = floor(mix(32.0, 64.0, ParamA) + 0.5);
    // the chords stay inside the round mirror, so pixels well outside it skip the rays
    bool outside = shape < 1.5 && length(p) > size + 0.035;
    if (shape > 1.5) count = floor(mix(28.0, 56.0, ParamA) + 0.5);
    float gone = smoothstep(0.15, 1.0, Tension) * 0.88;
    float width = max(0.0007, 0.55 * px);
    float group = mod(floor(Beat), 6.0);
    float glow_reach = 0.002 + 0.006 * Energy;
    float turn = Beat * TAU / 64.0;
    vec3 light = vec3(0.0);
    float total_core = 0.0, total_glow = 0.0, chosen_light = 0.0, photons = 0.0;

    // where the flare sits
    vec2 focus = vec2(0.0);

    // both ends of a chord step round the mirror by a fixed turn, so no ray needs its own sine
    float k = shape < 0.5 ? 2.0 : 4.0;
    float ray_step = TAU / count;
    vec2 va = vec2(cos(ray_step * 0.5), sin(ray_step * 0.5));
    vec2 vb = vec2(cos(k * ray_step * 0.5), sin(k * ray_step * 0.5));
    mat2 next_a = mat2(cos(ray_step), sin(ray_step), -sin(ray_step), cos(ray_step));
    mat2 next_b = mat2(cos(k * ray_step), sin(k * ray_step), -sin(k * ray_step), cos(k * ray_step));
    mat2 turn_a = mat2(cos(turn * 0.5), sin(turn * 0.5), -sin(turn * 0.5), cos(turn * 0.5));
    float lean = 1.5708 - turn * 0.5;
    mat2 turn_b = mat2(cos(lean), sin(lean), -sin(lean), cos(lean));
    float swing = sin(turn * 2.0);

    for (int i = 0; i < 64; i++) {
        float n = float(i);
        if (n >= count || outside) break;
        float u = (n + 0.5) / count;
        vec2 ca = va, cb = vb;
        va = next_a * va;
        vb = next_b * vb;
        float d, t, along;
        float fade = 1.0;

        if (shape < 1.5) {
            // times-table chords of a circle: their envelope is the caustic of a round mirror
            vec2 from = turn_a * ca * size;
            vec2 to = turn_b * cb;
            to = normalize(to + vec2(-to.y, to.x) * Bass * 0.16 * ca.y) * size;
            d = segment(p, from, to, t);
            along = t * length(to - from);
        } else if (shape < 2.5) {
            // a tilted bundle turned back by a hollow curve: only the bent rays show, they pile up in a comet
            float x = (u - 0.5) * 2.0 * size * 1.55;
            float f = size * (0.56 + 0.10 * swing);
            float low = -size * 0.72;
            float tilt = 0.30 + 0.20 * swing;
            vec2 from = vec2(sin(tilt), -cos(tilt));
            vec2 normal = normalize(vec2(-x / (2.0 * f), 1.0));
            vec2 back = from - 2.0 * dot(from, normal) * normal;
            back = normalize(back + vec2(-back.y, back.x) * Bass * 0.16 * ca.y);
            vec2 hit = vec2(x, low + x * x / (4.0 * f));
            focus = vec2(0.0, low) + vec2(sin(tilt), cos(tilt)) * f;
            d = segment(p, hit, hit + back * size * 2.1, t);
            along = t * size * 2.1;
            fade = smoothstep(0.0, 0.30, t) * (1.0 - 0.85 * smoothstep(0.45, 1.0, t));
        } else {
            // a fan whose outer rays cross much earlier than the inner ones: the crossings draw a cusp
            float h = (u - 0.5) * 2.0;
            float reach = 0.56 + 0.07 * swing - (0.24 + 0.14 * Bass) * h * h;
            float back_x = -0.46;
            focus = vec2(back_x + 0.52 + 0.07 * swing, 0.0);
            vec2 hit = vec2(back_x, h * size * 1.12);
            vec2 end = hit + (vec2(back_x + reach, 0.0) - hit) * 2.3;
            d = segment(p, hit, end, t);
            along = t * length(end - hit);
            fade = smoothstep(0.02, 0.36, t) * (1.0 - 0.85 * smoothstep(0.55, 1.0, t));
        }

        // far from this ray, or a ray that the build has put out
        if (d > 0.035 || (gone > 0.0 && hash(n + 3.0) < gone)) continue;

        float core = (1.0 - smoothstep(width - 0.7 * px, width + 0.7 * px, d)) * fade;
        float picked = 1.0 - step(0.5, abs(mod(n, 6.0) - group));
        total_core += core;
        total_glow += exp(-d / glow_reach) * fade;
        chosen_light += picked * (core + 0.35 * exp(-d / 0.006) * fade);
        float run = fract(along * 1.3 - Beat * 0.5 + hash(n));
        photons += exp(-d / 0.0028) * exp(-sq((run - 0.5) * 22.0)) * step(0.45, hash(n + 11.0));
    }

    float base = shape < 1.5 ? 0.30 : 0.38;
    float amount = 1.0 - exp(-total_core * (base + 0.5 * Drop));
    float haze = (1.0 - exp(-total_glow * 0.07)) * (0.20 + 0.35 * Energy);
    light.r = amount * 0.95 + haze;
    light.g = smoothstep(0.45, 1.0, amount) * 0.55;
    float spark = min(chosen_light, 1.0) * Snare;
    light += vec3(spark * 0.12, spark * 0.55, spark * 0.20);
    float run_light = min(photons, 1.0) * Hat;
    light += vec3(run_light * 0.4, run_light * 0.2, run_light);

    // the round mirror and the source on it
    if (shape < 1.5) {
        float body = 1.0 - smoothstep(width - px, width + px, abs(length(p) - size));
        focus = vec2(cos(turn * 0.5), sin(turn * 0.5)) * size;
        light.r += body * (0.18 + 0.82 * Drop);
        light.g += body * 0.16;
    }

    vec2 q = p - focus;
    float len = length(q);
    float flare = exp(-len / (0.006 + 0.026 * Kick)) * (0.25 + 0.75 * Kick)
        + exp(-abs(q.y) / 0.0016) * exp(-abs(q.x) / (0.02 + 0.16 * Kick)) * Kick;
    light += vec3(flare * 0.8, flare * 0.2, flare * flare * 0.9);

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
