/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Grid: rows of point sources fire thin beams through haze and cross into a lattice, mirror symmetric. Variant: 0 two rows crossing, 1 floor row with fans, 2 parallel weave, 3 cathedral (all beams aim at one point). ParamA number of sources, ParamB beam slant. Beat: the active beam steps from the centre outward. Kick: the sources flare. Snare: the active source opens a wedge of light. Hat: sparks on beam crossings. Bass: the fans spread. Energy: the beams and their haze widen, most in the first 8 beats of a drop. Tension: more beams stay on. Drop: every beam fires, then they leave from the outside in.",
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

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + 1.0), f.x), f.y);
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);
    float variant = floor(Variant + 0.5);
    float half_count = floor(mix(2.0, 5.0, ParamA) + 0.5);       // sources on each side of the centre one
    float spacing = min(0.70, aspect * 0.42) / half_count;
    float early = smoothstep(0.08, 0.25, Drop);                  // the first 8 beats of a drop
    float width = max(0.0011, 0.6 * px) * (1.0 + (0.05 + 1.05 * early) * Energy * Energy);
    float slant = mix(0.30, 0.95, ParamB) + 0.16 * Bass;
    float ease = smoothstep(0.0, 0.25, fract(Beat));            // the step falls on the beat
    float breathe = 0.05 * sin(Beat * 0.19635);

    vec3 light = vec3(0.0);
    float bottom = -0.34, top = 0.34;
    float wedge_total = 0.0;
    float cross_a = 0.0, cross_b = 0.0;

    for (int row = 0; row < 2; row++) {
        float side = row == 0 ? 1.0 : -1.0;                      // +1 fires upward from the bottom row
        if (row == 1 && variant > 0.5 && variant < 1.5) break;
        if (row == 1 && variant > 2.5) break;
        float base = row == 0 ? bottom : top;
        float reach_y = variant > 0.5 && variant < 1.5 ? 0.80 : top - bottom;
        for (int i = -5; i <= 5; i++) {
            float n = float(i);
            if (abs(n) > half_count) continue;
            float order = abs(n);                                // mirror pairs act together
            vec2 source = vec2(n * spacing, base);

            float phase = mod(floor(Beat) - order - (row == 1 ? 2.0 : 0.0), half_count + 1.0);
            float lead = mix(exp(-mod(phase - 1.0, half_count + 1.0) * 1.5), exp(-phase * 1.5), ease);
            float held = smoothstep(order / (half_count + 1.0), (order + 1.0) / (half_count + 1.0), Tension * 1.02);
            float burst = smoothstep(order / (half_count + 1.0) * 0.8, order / (half_count + 1.0) * 0.8 + 0.1, Drop);
            float level = 0.035 + 0.90 * lead + 0.26 * held + 0.55 * burst;

            // the source: a small still dot, the anchor of the whole look
            float dot_distance = length(p - source);
            float flare = Kick * (0.35 + 0.65 * lead);
            float point = 1.0 - smoothstep(0.0048, 0.0048 + px * 1.5, dot_distance);
            light.r += point * (0.45 + 0.55 * max(flare, lead));
            light.b += point * (flare * 0.8 + 0.3 * lead);
            light.r += exp(-dot_distance * 55.0) * flare * 0.7;

            for (int k = 0; k < 2; k++) {
                float turn = k == 0 ? -1.0 : 1.0;
                float angle;
                if (variant < 0.5) angle = turn * (slant + breathe);
                else if (variant < 1.5) angle = turn * (0.12 + 0.55 * slant * (0.25 + 0.75 * lead) + breathe);
                else if (variant < 2.5) angle = (k == 0 ? slant + breathe : slant * 0.22 - breathe) * side;
                else angle = 0.0;
                vec2 dir = vec2(sin(angle), cos(angle) * side);
                float far = reach_y / max(cos(angle), 0.15);
                if (variant > 2.5) {
                    vec2 aim = vec2(turn * (0.02 + 0.35 * Bass + 0.20 * (slant - 0.3)), 0.24 + 0.05 * sin(Beat * 0.19635));
                    dir = normalize(aim - source);
                    far = length(aim - source) * 1.45;
                }
                vec2 rel = p - source;
                float along = dot(rel, dir);
                if (along < 0.0 || along > far) continue;
                float off = abs(rel.x * dir.y - rel.y * dir.x);
                float fade = (1.0 - 0.55 * along / far) * smoothstep(far, far - 0.06, along);
                float core = 1.0 - smoothstep(width - px * 0.8, width + px * 0.8, off);
                float haze = exp(-off * (122.0 - (15.0 + 47.0 * early) * Energy)) * (0.07 + (0.02 + 0.15 * early) * Energy);
                float beam = (core + haze) * fade * level;
                bool accent = k == 1 && variant > 1.5 && variant < 2.5 ? true : row == 1 && variant < 0.5;
                if (accent) light.g += beam * 0.85;
                else light.r += beam;
                light.b += core * fade * lead * lead * 0.25;
                if (k == 0) cross_a += core * fade; else cross_b += core * fade;
            }

            // snare: the running source opens a soft wedge
            vec2 rel = p - source;
            float up = rel.y * side;
            if (up > 0.0 && Snare > 0.01) {
                float spread = abs(atan(rel.x, up));
                float wedge = smoothstep(0.34, 0.0, spread) * exp(-length(rel) * 3.2) * lead * Snare;
                wedge_total += wedge;
            }
        }
    }

    // haze that moves slowly, so the light has a body
    float smoke = 0.55 + 0.9 * noise(p * vec2(5.0, 7.0) + vec2(Beat * 0.09, -Beat * 0.05));
    light *= mix(1.0, smoke, 0.45);
    light.g += wedge_total * smoke * 0.75;

    // hat: round sparks, most of them sitting on the beams
    float on_beam = clamp(cross_a + cross_b, 0.0, 1.0);
    vec2 grid_uv = p * 22.0;
    vec2 cell = fract(grid_uv) - 0.5;
    float seed = hash(floor(grid_uv) + floor(Beat * 2.0) * 5.1);
    cell += (vec2(hash(floor(grid_uv) + 3.0), hash(floor(grid_uv) + 5.0)) - 0.5) * 0.6;
    float spark = exp(-dot(cell, cell) * 70.0) * step(0.80, seed) * step(abs(p.y), 0.34)
        * step(abs(p.x), spacing * half_count + 0.1);
    light.b += spark * Hat * (0.45 + 1.2 * on_beam);

    // the two rails
    float rail = 1.0 - smoothstep(0.0, px * 1.4, min(abs(p.y - bottom), abs(p.y - top)) - 0.0002);
    if (variant > 0.5 && variant < 1.5 || variant > 2.5) rail *= step(p.y, 0.0);
    light.r += rail * 0.16 * smoothstep(spacing * half_count + 0.12, spacing * half_count, abs(p.x));

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
