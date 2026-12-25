/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Field: one huge form of stacked paper reliefs, cut apart so that the halves no longer match. Variant: 0 one cut, 1 two cuts, 2 upright cut with the other face, 3 torn like a page. ParamA ring width, ParamB cut angle. Beat: new rings grow from the heart, the halves slide. Kick: the smaller part jumps along the cut. Snare: the wound opens. Hat: sparks on the cut. Bass: the form swells. Energy: depth of the relief. Tension: the halves pull apart. Drop: they are thrown apart and light fills the wound.",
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

// The whole, unbroken picture. turned: 0 the face that stays, 1 the face of the part that was cut off.
vec2 form(vec2 q, vec2 heart, float turned, float px) {
    vec2 v = q - heart;
    float len = length(v);
    float angle = atan(v.y, v.x);
    float swell = 0.5 + 0.9 * Bass;
    float organic = 1.0 + 0.115 * sin(angle * 2.0 + 1.3 + sin(Beat * TAU / 64.0))
                        + 0.055 * swell * sin(angle * 3.0 - Beat * TAU / 48.0 + len * 3.0)
                        + 0.028 * swell * sin(angle * 5.0 + Beat * TAU / 32.0 - len * 5.0);
    float width = mix(0.11, 0.24, ParamA);
    float u = len * organic / width - Beat / 8.0;
    float ring = floor(u);
    float f = u - ring;
    float inside = f * width;                       // distance from the layer above
    float outside = (1.0 - f) * width;              // distance to this layer's own edge

    vec2 sun = vec2(cos(2.2 + 0.5 * sin(Beat * TAU / 64.0)), sin(2.2 + 0.5 * sin(Beat * TAU / 64.0)));
    float facing = dot(v / max(len, 1e-4), sun);    // +1 where the edge of a layer looks at the light
    float deep = 0.60 + 0.40 * Energy;

    float n = mod(ring, 6.0);
    float level = n < 0.5 ? 0.55 : n < 1.5 ? 0.16 : n < 2.5 ? 0.34 : n < 3.5 ? 0.07 : n < 4.5 ? 0.45 : 0.22;
    float red = step(3.5, mod(ring + floor(Beat / 8.0), 7.0)) * step(mod(ring + floor(Beat / 8.0), 7.0), 4.5);
    red = max(red, turned * step(1.5, n) * step(n, 2.5));

    // a layer is a slab: round shoulder at its edge, soft shadow from the one above it
    float shoulder = exp(-outside / 0.022);
    float shadow = exp(-inside / (0.018 + 0.030 * deep * (0.5 - 0.5 * facing) + 0.008));
    float tone = level * (0.82 + 0.36 * f + 0.22 * facing * (1.0 - f));
    tone *= 1.0 - 0.88 * deep * shadow;
    tone += shoulder * (0.10 + 0.42 * max(facing, 0.0)) * deep;
    tone *= 1.0 - 0.45 * shoulder * max(-facing, 0.0);

    // engraved lines, the fine scale; they leave where they would alias
    float fine = f * 5.0 + 0.6 * noise(v / max(len, 1e-4) * 3.0 + ring * 7.1);
    float line = 1.0 - smoothstep(0.04, 0.04 + 5.0 * px / width, abs(fract(fine) - 0.5));
    tone *= 1.0 - 0.16 * line * smoothstep(0.1, 0.4, f);

    tone *= 1.16;
    vec2 light = mix(vec2(tone, 0.04 * tone), vec2(0.03 * tone, tone * 1.15), red);
    // the heart: what is left of love
    float heart_glow = exp(-len * len / (0.010 + 0.012 * Bass));
    light = mix(light, vec2(0.0, 0.85 - 0.35 * f), heart_glow);
    return light;
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 p = (isf_FragNormCoord - 0.5) * vec2(aspect, 1.0);
    float variant = floor(Variant + 0.5);

    float lean = mix(0.10, 0.75, ParamB) + 0.05 * sin(Beat * TAU / 32.0);
    if (variant > 1.5) lean *= 0.25;
    vec2 across = vec2(cos(lean), -sin(lean));      // normal of the cut, toward the smaller part
    vec2 along = vec2(-across.y, across.x);
    vec2 base = vec2(aspect * (variant > 1.5 && variant < 2.5 ? 0.04 : 0.13), 0.0);
    vec2 heart = base + along * (0.04 * sin(Beat * TAU / 48.0));

    float open = 0.035 + 0.034 * Snare + 0.085 * Tension * Tension + 0.20 * Drop;
    float slide = 0.24 + 0.055 * sin(Beat * TAU / 16.0) + 0.110 * Kick + 0.10 * Tension + 0.12 * Drop;

    float d = dot(p - base, across);
    float side;                  // signed distance to the nearest lip, positive on solid ground
    vec2 q = p;
    float turned = 0.0;
    float cut_at = 0.0;          // position along the cut, for the sparks

    float torn = 0.0;            // 1 on the fibres of a torn edge

    if (variant > 2.5) {
        // torn like a page: the edge is rough, the smaller part swings away from a point near the floor
        float t = dot(p - base, along);
        float rough = 0.075 * (noise(vec2(t * 5.0, 1.0)) - 0.5) + 0.028 * (noise(vec2(t * 19.0, 2.0)) - 0.5)
                    + 0.008 * (noise(vec2(t * 90.0, 3.0)) - 0.5);
        float gap = open + max(t + 0.45, 0.0) * (0.035 + 0.09 * Tension + 0.16 * Drop + 0.02 * sin(Beat * TAU / 8.0));
        float torn_d = d + rough;
        side = torn_d > gap ? torn_d - gap : -torn_d;
        cut_at = t;
        if (torn_d > gap * 0.5) {
            float swing = 0.06 + 0.45 * open;
            vec2 pivot = base - along * 0.55;
            vec2 v = p - across * open - pivot;
            q = pivot + vec2(v.x * cos(swing) - v.y * sin(swing), v.x * sin(swing) + v.y * cos(swing))
                - along * slide * 0.5;
            turned = 1.0;
        }
        torn = exp(-max(side, 0.0) / 0.011) * step(-px, side) * (0.35 + 0.65 * noise(q * vec2(230.0, 160.0)));
    } else if (variant > 0.5 && variant < 1.5) {
        float second = dot(p - base + across * 0.62, across);   // a second cut, parallel
        float lip_a = d > 0.0 ? d - open : -d - open * 0.4;
        float lip_b = second > 0.0 ? second - open * 0.5 : -second - open * 0.5;
        side = min(lip_a, lip_b);
        cut_at = dot(p, along) + (abs(second) < abs(d) ? 5.0 : 0.0);
        if (d > 0.0) { q = p - across * open - along * slide; turned = 1.0; }
        else if (second < 0.0) { q = p + across * open * 0.5 + along * slide * 0.8; }
    } else {
        side = d > 0.0 ? d - open : -d - open * 0.3;
        cut_at = dot(p, along);
        if (d > 0.0) { q = p - across * open - along * slide; turned = 1.0; }
        else q = p + across * open * 0.3;
    }

    vec2 light = form(q, heart, turned * (variant > 1.5 && variant < 2.5 ? 1.0 : 0.0), px);

    // the cut off part is turned away from the light and stands lower
    if (turned > 0.5) light *= variant > 1.5 && variant < 2.5 ? 0.90 : 0.72;
    if (turned > 0.5 && variant > 1.5 && variant < 2.5) light = light.yx;
    if (turned > 0.5) light *= 1.0 - 0.80 * exp(-max(side, 0.0) / 0.055);
    else light += vec2(0.16, 0.0) * exp(-max(side, 0.0) / 0.012);

    // paper grain, fixed to the piece
    float grain = noise(q * 260.0) - 0.5 + 0.8 * (noise(q * vec2(34.0, 90.0)) - 0.5);
    light *= 1.0 + 0.15 * grain;

    // the wound: dark inside, two hot lips
    float solid = smoothstep(-px, px, side);
    float depth = clamp(-side / max(open, 0.01), 0.0, 1.0);
    if (solid < 1.0) {
        // under the cut lies the same form, far below: it glows when the halves are thrown apart
        vec2 below = form(p * 1.7 + vec2(-1.15, 0.45), heart, 0.0, px * 1.7);
        float glow = (below.x + below.y) * (0.30 + 0.55 * Drop + 0.35 * Tension);
        float covered = smoothstep(0.0, 0.07, -side);
        vec2 wound = vec2(0.10 * glow, 0.02 + glow + 0.18 * Drop) * (0.25 + 0.75 * covered);
        light = mix(wound, light, solid);
    }
    float lip = exp(-abs(side) / (0.0035 + 0.004 * Snare));
    light.y = max(light.y, lip * 0.88);
    light.x *= 1.0 - lip * 0.7;

    float cell = cut_at * 26.0;
    float spark = step(0.80, hash(vec2(floor(cell), floor(Beat * 2.0)))) * Hat;
    float dot_shape = exp(-pow((fract(cell) - 0.5) / 26.0 / 0.008, 2.0) - pow(side / 0.006, 2.0));

    gl_FragColor = vec4(clamp(vec3(light, spark * dot_shape + 0.40 * torn), 0.0, 1.0), 1.0);
}
