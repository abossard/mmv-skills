/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Tunnel: a climb up a shaft between dark towers toward an opening of sky. Variant: 0 square shaft, 1 slot canyon that rolls slowly, 2 twin towers with open sides, 3 six-sided well. ParamA windows that are on, ParamB shaft width. Beat: the climb. Kick: one floor of windows runs up from the viewer. Snare: the corner edges light in accent. Hat: single windows flicker. Bass: the shaft opens. Energy: glow of the sky. Tension: floors switch on and the climb leans. Drop: the sky flares and all floors light.",
  "CATEGORIES": ["tunnel"],
  "CREDIT": "mmv-skills",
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

vec2 turn(vec2 v, float angle) { return vec2(cos(angle) * v.x - sin(angle) * v.y, sin(angle) * v.x + cos(angle) * v.y); }

// a band of half width `half_size` around 0, anti-aliased by the pixel size w in the same units
float band(float x, float half_size, float w) { return clamp((half_size - abs(x)) / w + 0.5, 0.0, 1.0); }

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    float variant = floor(Variant + 0.5);
    float lift = smoothstep(0.0, 1.0, Tension);
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);
    vec2 eye = vec2(0.10 * sin(Beat * TAU / 48.0), 0.12 + 0.03 * sin(Beat * TAU / 32.0));
    float roll = 0.06 * sin(Beat * TAU / 64.0) + lift * 0.35;
    if (variant > 0.5 && variant < 1.5) roll += 0.5 + Beat * TAU / 256.0;
    vec2 q = turn(p - eye, roll);

    // the shaft's cross section: t = 1/depth, wall = which face, side = position across that face (-1..1)
    float width = mix(0.26, 0.52, ParamB) * (1.0 + 0.14 * Bass);
    vec2 half_size = vec2(width, width * 0.8);
    float t, wall, side, face_width;
    if (variant < 0.5 || (variant > 1.5 && variant < 2.5)) {
        if (variant > 1.5) half_size = vec2(width * 0.62, width * 1.7);
        vec2 n = q / half_size;
        bool left_right = abs(n.x) > abs(n.y);
        t = max(abs(n.x), abs(n.y));
        wall = left_right ? (q.x > 0.0 ? 0.0 : 1.0) : (q.y > 0.0 ? 2.0 : 3.0);
        side = left_right ? n.y / t : n.x / t;
        face_width = left_right ? half_size.y : half_size.x;
    } else if (variant < 1.5) {
        half_size = vec2(width * 0.55, width * 4.0);
        t = max(abs(q.x) / half_size.x, 1e-4);
        wall = q.x > 0.0 ? 0.0 : 1.0;
        side = q.y / (t * half_size.y) * 3.0;
        face_width = half_size.y / 3.0;
    } else {
        float sector = floor(atan(q.y, q.x) / (TAU / 6.0) + 0.5);
        vec2 local = turn(q, -sector * TAU / 6.0);
        t = local.x / width;
        wall = mod(sector, 6.0);
        side = local.y / (max(local.x, 1e-4) * 0.57735);
        face_width = width * 0.57735;
    }
    t = max(t, 1e-4);
    float depth = 1.0 / t;
    float travel = Beat + 0.10 * sin(Beat * TAU);
    float height = depth * 1.6 + travel * 0.5;                  // world height on the wall

    // each face holds several towers; each tower is a grid of windows
    float columns = variant > 2.5 ? 4.0 : 8.0;
    float column_at = (side * 0.5 + 0.5) * columns;
    float column = min(floor(column_at), columns - 1.0);
    float tower = floor(column / 2.0) + wall * 7.0;
    vec2 cell = vec2(column, mod(floor(height * 4.0), 288.0));
    vec2 in_cell = vec2(fract(column_at) - 0.5, fract(height * 4.0) - 0.5);

    // pixel size in cell units
    float screen_cell = t * face_width * 2.0 / columns;
    float wx = px / max(screen_cell, 1e-4);
    float wy = px * 4.0 * 1.6 * depth * depth * max(width, 0.2) / max(length(q) * depth, 1e-4);
    float blur = smoothstep(0.18, 0.55, max(wy, wx));                     // far floors melt into their mean

    float seed = hash(cell + wall * 31.0);
    float floor_seed = hash(vec2(cell.y, tower));
    float share = mix(0.23, 0.65, ParamA) + 0.25 * lift + 0.4 * Drop;
    float on = step(1.0 - share, mix(seed, floor_seed, 0.65));
    float window = band(in_cell.x, 0.34, wx) * band(in_cell.y, 0.20, max(wy, 1e-4));
    window = mix(window, 0.27, blur);
    on = mix(on, share, blur * 0.7);

    float near_fade = smoothstep(0.0, 0.45, depth) * (1.0 - smoothstep(1.6, 2.6, t));
    float far_fade = exp(-depth * 0.34);
    float fog = near_fade * far_fade;
    float shade = wall < 0.5 ? 1.0 : wall < 1.5 ? 0.6 : wall < 2.5 ? 0.8 : 0.45;

    vec3 light = vec3(0.0);
    light.r += window * on * (0.20 + 0.38 * hash(cell + 4.0)) * shade;
    light.r += window * 0.022 * shade;                           // dark glass still shows the wall

    // the floor that runs up with each kick
    float level = mix(1.1, 5.0, clamp(1.0 - Kick, 0.0, 1.0));
    float kick_floor = exp(-pow((depth - level) / (0.12 + level * 0.16), 2.0)) * sqrt(Kick);
    light.r += window * kick_floor * 0.8 + window * step(0.55, seed) * kick_floor * 0.4;
    light.b += window * kick_floor * 0.30;
    light.r += window * Drop * 0.35 * step(0.35, seed);

    // flickering windows
    float spark = step(0.93, hash(cell + wall * 3.0 + mod(floor(Beat * 2.0 + 0.5), 289.0) * vec2(17.0, 5.0))) * Hat * (1.0 - blur);
    light.g += window * spark * 1.3;
    light.b += window * spark * 0.5;

    // gaps between towers stay black; corner edges and tower edges are drawn as fine lines
    float tower_edge = abs(fract(column_at / 2.0 + 0.5) - 0.5) * 2.0 * screen_cell;
    light *= smoothstep(0.0, screen_cell * 0.35, tower_edge);
    float corner = (1.0 - abs(side)) * t * face_width;
    if (variant > 0.5 && variant < 1.5) corner = abs(abs(q.x) - half_size.x / 3.6);
    float edge = 1.0 - smoothstep(px * 0.6, px * 2.2, corner);
    float slot = variant > 0.5 && variant < 1.5 ? exp(-q.y * q.y * 16.0) : 1.0;     // the canyon's sky fades to its ends
    light.g += edge * (0.14 + 0.85 * Snare) * (variant > 0.5 && variant < 1.5 ? slot / max(t, 0.3) : 1.0);
    light.r += (1.0 - smoothstep(px * 0.4, px * 1.8, tower_edge)) * 0.07;
    light *= fog;

    // the same floor as a ledge of light around the shaft
    float ledge = 1.0 - smoothstep(px * 0.8, px * 3.0, abs(t - 1.0 / level) * max(width, 0.2));
    light.r += ledge * sqrt(Kick) * 0.45;

    // the opening of sky at the top, soft and calm, framed by its own thin rim
    float sky = smoothstep(3.2, 8.0, depth);
    float glow = exp(-length(q) / (0.05 + 0.08 * Energy));
    light.g += (sky * (0.05 + 0.34 * glow * glow + 0.3 * Drop) + exp(-length(q) * 9.0) * 0.06) * slot;
    light.r *= 1.0 - sky;
    light.b += exp(-dot(q, q) / 0.0009) * (0.45 + 0.55 * Drop) + sky * glow * Drop * 0.6;
    float rim = (1.0 - smoothstep(px * 0.5, px * 2.0, abs(t - 1.0 / 4.2) * max(width, 0.2))) * slot;
    light.g += rim * (0.22 + 0.55 * Snare);

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
