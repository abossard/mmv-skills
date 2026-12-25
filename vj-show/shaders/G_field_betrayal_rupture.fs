/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Field: thick slabs of one ground break apart over a glowing depth. Variant: 0 one great fault, 1 and 2 the ground splits toward the horizon, 3 loose floes over a second floor. ParamA slab size, ParamB slab thickness. Beat: the halves breathe, the depth flows. Kick: the break jolts wider. Snare: the hairlines open. Hat: sparks rise out of the fault. Bass: the depth burns wider. Energy: relief. Tension: the break widens. Drop: it gapes open.",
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

vec2 hash2(vec2 p) { return vec2(hash(p), hash(p + 19.19)); }

float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0)), f.x), f.y);
}

// cells -> distance to the nearest border, the direction toward it, the cell's own number
vec4 cells(vec2 q) {
    vec2 cell = floor(q), f = fract(q);
    vec2 best = vec2(0.0), nearest = vec2(0.0);
    float first = 8.0;
    for (int y = -1; y <= 1; y++) {
        for (int x = -1; x <= 1; x++) {
            vec2 g = vec2(float(x), float(y));
            vec2 r = g + 0.12 + 0.76 * hash2(cell + g) - f;
            float d = dot(r, r);
            if (d < first) { first = d; nearest = r; best = g; }
        }
    }
    float edge = 8.0;
    vec2 toward = vec2(0.0, 1.0);
    for (int y = -1; y <= 1; y++) {
        for (int x = -1; x <= 1; x++) {
            vec2 g = best + vec2(float(x), float(y));
            vec2 r = g + 0.12 + 0.76 * hash2(cell + g) - f;
            vec2 between = r - nearest;
            float l = dot(between, between);
            if (l > 0.0001) {
                vec2 n = between / sqrt(l);
                float d = dot(0.5 * (nearest + r), n);
                if (d < edge) { edge = d; toward = n; }
            }
        }
    }
    return vec4(edge, toward, hash(cell + best + 5.3));
}

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    vec2 screen = (isf_FragNormCoord - 0.5) * vec2(aspect, 1.0);
    float variant = floor(Variant + 0.5);
    if (variant > 0.5 && variant < 1.5) variant = 2.0;                           // 1 reads as a nerve cell
    float floor_view = variant > 1.5 && variant < 2.5 ? 1.0 : 0.0;

    // variant 2 looks across the ground: far things are small
    vec2 p = screen;
    float horizon = 0.30;
    float scale = 1.0;                               // ground length of one screen length here
    if (floor_view > 0.5) {
        float below = max(horizon - screen.y, 0.015);
        scale = 0.62 / below;
        p = vec2(screen.x * scale, 1.3 - scale * 0.75);
    }

    float breathe = 0.008 * sin(Beat * TAU / 16.0);
    float open = 0.030 + breathe + 0.022 * Kick + 0.085 * Tension * Tension + 0.17 * Drop;
    float thick = mix(0.015, 0.075, ParamB);

    // the break: signed distance d from it, the direction away from it
    float d;
    vec2 away;
    float jag = 0.16 * (noise(p * 2.3) - 0.5) + 0.07 * (noise(p * 6.5) - 0.5);
    float gape = 1.0;                                // how far the break opens here
    if (variant > 0.5 && variant < 1.5) {
        vec2 v = p - vec2(0.18, -0.04);
        float len = max(length(v), 1e-4);
        float a = atan(v.y, v.x);
        float turned = (a + 0.28 * sin(a * 2.0 + 1.0) + jag * 0.9 / (len + 0.12)) * 5.0 / TAU;
        float off = (fract(turned) - 0.5) * TAU / 5.0;
        d = off * len;
        away = vec2(-v.y, v.x) / len * sign(off);
        gape = 0.25 + 1.1 * exp(-len / 0.45);
        float hole = len - 0.045 - open * 0.8 + jag * 0.3;
        if (hole < abs(d)) { d = max(hole, 0.0) + 0.0001; away = v / len; }
    } else {
        vec2 n = floor_view > 0.5 ? vec2(1.0, -0.20) : vec2(0.90, -0.44);
        n = normalize(n);
        d = dot(p - vec2(0.08, 0.0), n) + jag + 0.10 * sin(p.y * 2.7 + 1.0);
        away = n * sign(d);
    }
    float reach = abs(d);
    float near_break = exp(-reach / 0.30);
    if (variant > 2.5) near_break = 0.55 + 0.45 * near_break;

    float chasm = open * gape;
    float crack = 0.0018 + (0.022 + 0.030 * Snare + 0.055 * Tension + 0.09 * Drop) * near_break;
    if (variant > 2.5) crack = 0.030 + 0.025 * Snare + 0.050 * Tension + 0.09 * Drop;

    float size = mix(0.30, 0.66, ParamA) * (variant > 2.5 ? 0.85 : 1.0);
    vec2 wob = vec2(noise(p * 7.0) - 0.5, noise(p * 7.0 + 9.0) - 0.5) * 0.11
             + vec2(noise(p * 23.0) - 0.5, noise(p * 23.0 + 9.0) - 0.5) * 0.028;
    // the two sides of one fault slide apart; rays from one point only open, or slabs would tear between them
    vec2 shift = variant > 0.5 && variant < 1.5 ? vec2(0.0) : away * chasm;
    vec2 q = (p - shift + wob) / size + vec2(2.0, 0.0);

    vec4 top = cells(q);
    float inside = min(top.x * size - crack * 0.5, reach - chasm);
    vec2 sun = normalize(vec2(-0.55 + 0.35 * sin(Beat * TAU / 48.0), 0.75));
    float soft = px * scale * 1.1;

    // the depth
    vec2 flow_at = p * 2.2 + vec2(0.0, -Beat * 0.06);
    float flow = noise(flow_at + 1.3 * vec2(noise(flow_at * 1.7), noise(flow_at * 1.7 + 4.0)));
    float fire = exp(-reach / (0.085 + 0.11 * Bass + 0.20 * Drop));
    float crust = abs(noise(p * 11.0 + vec2(flow * 3.0, -Beat * 0.11)) - 0.5) * 2.0;
    vec2 light = vec2(0.03 + 0.06 * flow, 0.04 + fire * (0.30 + 0.95 * flow * flow) * (0.55 + 0.80 * crust)
                                          + 0.20 * flow * near_break);
    float white = fire * fire * flow * flow * (0.10 + 0.55 * Drop);
    if (variant > 2.5) {
        // a second floor, far below, drifting the other way
        vec4 deep = cells((p + wob * 1.6) / (size * 0.62) + vec2(7.0 - Beat / 40.0, 3.0));
        float slab = smoothstep(0.0, 0.22, deep.x);
        light = mix(light * 0.6, vec2(0.04 + 0.19 * deep.w, 0.04 * fire), slab);
    }

    // side wall: the same slab seen a little lower, only where its top does not hide it
    vec4 low = vec4(0.0);
    float wall = 0.0;
    if (inside < soft) {
        low = cells(q + vec2(0.0, thick * scale) / size);
        wall = smoothstep(-soft, soft, min(low.x * size - crack * 0.5, reach - chasm));
    }
    if (wall > 0.0) {
        float drop_down = clamp(-inside / max(thick * scale, 0.01), 0.0, 1.0);
        float stripe = noise(vec2(p.x * 90.0, low.w * 40.0)) - 0.5;
        vec2 side = vec2(0.035 + 0.08 * low.w, (0.06 + 0.62 * drop_down * drop_down) * (0.20 + 0.80 * fire));
        side *= 1.0 + 0.55 * stripe;
        light = mix(light, side, wall);
    }

    float cover = smoothstep(-soft, soft, inside);
    if (cover > 0.0) {
        float id = top.w;
        vec2 tilt = vec2(hash(vec2(id, 1.0)), hash(vec2(id, 2.0))) - 0.5;
        vec2 local = (p - shift) / size;
        float level = 0.07 + 0.34 * id * id + 0.15 * max(dot(tilt * 2.0, sun), 0.0);
        float slope = dot(fract(local * 0.5 + id) - 0.5, tilt);
        float tone = level * (0.90 + 0.55 * sin(dot(local, tilt) * 3.0 + id * TAU)) * (0.70 + 0.55 * Energy);
        tone = max(tone + slope * 0.06, 0.02);

        // strata: the lines of one old ground, broken with it
        float height = noise((p - shift) * 1.9) * 15.0 + noise((p - shift) * 6.0) * 1.5;
        float line = 1.0 - smoothstep(0.03, 0.03 + 30.0 * px * scale, abs(fract(height) - 0.5));
        tone *= 1.0 + 0.55 * line * (1.0 - smoothstep(0.02, 0.06, px * scale * 10.0));
        float fine = 1.0 - smoothstep(0.3, 0.8, px * scale * 150.0);
        tone *= 1.0 + 0.20 * fine * (noise((p - shift) * 150.0) - 0.5) + 0.22 * (noise((p - shift) * 28.0) - 0.5);

        vec2 slab = vec2(tone, 0.03 * tone);
        // bevel: the border nearest to this point decides whether the edge sees the light
        float bevel = exp(-max(inside, 0.0) / (0.011 * scale));
        float facing = reach - chasm < top.x * size - crack * 0.5 ? dot(-away, sun) : dot(top.yz, sun);
        slab.x += bevel * max(facing, 0.0) * 0.55;
        slab.x *= 1.0 - bevel * max(-facing, 0.0) * 0.6;
        // heat of the depth on the lips of the slabs
        slab.y += exp(-max(inside, 0.0) / (0.006 * scale)) * (0.12 + 0.70 * fire);
        slab.y += 0.20 * fire * exp(-max(inside, 0.0) / 0.07);

        light = mix(light, slab, cover);
    }

    // sparks out of the fault
    vec2 grid = vec2(screen.x * 34.0, screen.y * 16.0 - Beat * 2.0);
    vec2 f = fract(grid) - 0.5;
    float seed = hash(floor(grid));
    float spark = step(0.90, seed) * exp(-f.x * f.x * 60.0 - f.y * f.y * 14.0) * exp(-reach / 0.20) * Hat;
    light.y += spark;
    white += spark * 0.6;

    if (floor_view > 0.5) {
        // the far ground sinks into haze, above it the glow of the break
        float far = smoothstep(horizon - 0.26, horizon - 0.025, screen.y);
        float fork = 0.08 - 0.20 * horizon;
        float sky_glow = exp(-pow((screen.x - fork * 0.6) / (0.20 + 0.25 * Bass + 0.4 * Drop), 2.0));
        vec2 haze = vec2(0.06 + 0.10 * sky_glow, 0.10 + 0.45 * sky_glow);
        light = mix(light, haze, far * far * 0.35 + far * 0.65);
        white *= 1.0 - far;
        if (screen.y > horizon - 0.02) {
            float up = max(screen.y - horizon, 0.0);
            float clouds = noise(vec2(screen.x * 2.2 + Beat * 0.02, up * 11.0)) * noise(vec2(screen.x * 5.0, up * 4.0 - Beat * 0.03));
            vec2 sky = haze * exp(-up * 6.5) + vec2(0.05 + 0.30 * clouds, 0.06 * clouds);
            light = mix(light, sky, smoothstep(horizon - 0.02, horizon + 0.01, screen.y));
            white *= 1.0 - smoothstep(horizon - 0.06, horizon - 0.02, screen.y);
        }
    }

    gl_FragColor = vec4(clamp(vec3(light, white), 0.0, 1.0), 1.0);
}
