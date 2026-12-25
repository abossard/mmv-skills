/*{
  "ISFVSN": "2.0",
  "DESCRIPTION": "Tunnel: the inside of a round tube of dark cells, flying toward a far mouth. Variant: 0 honeycomb, 1 data rows that turn against each other, 2 diamond lattice with a slow screw, 3 long light dashes on rails. ParamA cells around the tube, ParamB share of cells that stay lit. Beat: forward flight. Kick: one ring of light runs from the mouth to the viewer. Snare: six rails light in accent. Hat: single cells spark. Bass: the mouth widens. Energy: mouth light reaches farther up the wall. Tension: the tube screws into a twist. Drop: the walls fill with light.",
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

void main() {
    float aspect = RENDERSIZE.x / RENDERSIZE.y;
    float px = 1.0 / RENDERSIZE.y;
    float variant = floor(Variant + 0.5);
    vec2 p = vec2((isf_FragNormCoord.x - 0.5) * aspect, isf_FragNormCoord.y - 0.5);
    vec2 mouth_at = vec2(sin(Beat * TAU / 64.0) * 0.13, sin(Beat * TAU / 40.0) * 0.06);
    // the wall bends: far parts follow the mouth, near parts stay around the screen centre
    vec2 q = p - mouth_at / (1.0 + 5.0 * dot(p, p));
    float r = max(length(q), 1e-4);
    float a = atan(q.y, q.x) / TAU + 0.5;

    float around = 2.0 * floor(mix(9.0, 20.0, ParamA) + 0.5);       // even, so every lattice closes on itself
    float unit = TAU * r / around;                                   // screen size of one lattice unit here
    float aa = px / unit;                                            // one pixel in lattice units
    float travel = Beat + 0.11 * sin(Beat * TAU);
    float deep = log(r) * around / TAU;                              // conformal depth: cells keep their shape
    float screw = smoothstep(0.0, 1.0, Tension) * 1.4 + (variant > 1.5 && variant < 2.5 ? 0.5 : 0.0);
    float x = a * around + deep * screw + Beat / 16.0;
    float y = deep - travel * 1.0;

    vec2 id, local;
    float edge_distance;                                             // inside the cell, in lattice units
    if (variant < 0.5) {
        vec2 step_size = vec2(1.0, 1.7320508);
        vec2 g = vec2(x, y);
        vec2 first = mod(g, step_size) - step_size * 0.5;
        vec2 second = mod(g - step_size * 0.5, step_size) - step_size * 0.5;
        local = dot(first, first) < dot(second, second) ? first : second;
        id = floor((g - local) * vec2(2.0, 1.1547005) + 0.5);
        id.x = mod(id.x, around * 2.0);
        edge_distance = 0.5 - max(abs(local.x), dot(abs(local), vec2(0.5, 0.8660254)));
    } else if (variant < 1.5) {
        float row = floor(y * 1.5);
        float speed = (hash(vec2(row, 5.0)) - 0.5) * 1.2;
        float along = (x + Beat * speed) * 0.5;
        id = vec2(mod(floor(along), around * 0.5), row);
        local = vec2(fract(along) - 0.5, fract(y * 1.5) - 0.5) * vec2(2.0, 0.6667);
        vec2 d = vec2(1.0, 0.3333) - abs(local) - vec2(0.12, 0.13);
        edge_distance = min(d.x, d.y);
    } else if (variant < 2.5) {
        vec2 g = vec2(x + y, x - y) * 0.5;
        id = floor(g);
        vec2 sum = vec2(id.x + id.y, id.x - id.y);
        sum.x = mod(sum.x, around);
        id = sum;
        local = fract(g) - 0.5;
        edge_distance = (0.5 - max(abs(local.x), abs(local.y))) * 1.4142;
    } else {
        float column = floor(x);
        float speed = 0.3 + 0.9 * hash(vec2(mod(column, around), 9.0));
        float along = (y - travel * speed) / 4.0 + hash(vec2(mod(column, around), 2.0));
        id = vec2(mod(column, around), floor(along));
        local = vec2(fract(x) - 0.5, (fract(along) - 0.5) * 4.0);
        vec2 d = vec2(0.20, 1.5) - abs(local);
        edge_distance = min(d.x, d.y);
    }

    id.y = mod(id.y, 289.0);
    float resolve = smoothstep(2.5, 9.0, unit / px);                 // fade the lattice before it aliases
    float opening = 0.045 + 0.075 * Bass;
    float wall = smoothstep(opening * 0.7, opening * 2.4, r);
    float fog = wall * resolve * smoothstep(0.0, 0.42, r) * (1.0 - 0.35 * smoothstep(0.55, 1.05, r));
    float from_mouth = exp(-(r - opening) / (0.10 + 0.22 * Energy));

    float thick = max(aa * 0.7, 0.018);
    float line = 1.0 - smoothstep(thick - aa, thick + aa, abs(edge_distance - thick));
    float inside = smoothstep(-aa, aa, edge_distance - 0.07);
    float seed = hash(id);

    // one ring per kick, running outward
    float ring_at = mix(log(opening * 2.6), log(1.1), clamp(1.0 - Kick, 0.0, 1.0));
    float ring = exp(-pow((log(r) - ring_at) / 0.22, 2.0)) * Kick;

    // every fourth depth of cells is a rib that carries more light
    float rib = exp(-pow(sin(y * TAU / 14.0) * 3.2, 2.0));

    float share = mix(0.008, 0.09, ParamB);
    float held = step(1.0 - share, seed) * (0.55 + 0.45 * sin(Beat * TAU / 8.0 + seed * 40.0));
    float spark = step(variant > 2.5 ? 0.84 : 0.94, hash(id + mod(floor(Beat * 2.0 + 0.5), 289.0) * vec2(13.0, 7.0))) * Hat;

    float rail_at = abs(fract(a * 6.0 + 0.25) - 0.5) * TAU * r / 6.0;
    float rail = (1.0 - smoothstep(px, px * 2.6, rail_at)) * wall;

    // one soft key light circles the tube, so most of the wall stays in shadow
    float facing = 0.5 + 0.5 * cos(a * TAU - Beat * TAU / 32.0);
    float key = mix(0.16 + 0.84 * facing * facing, 1.0, max(ring, Drop * 0.6));

    vec3 light = vec3(0.0);
    float solid = variant > 2.5 || (variant > 0.5 && variant < 1.5) ? 1.0 : 0.0;
    if (solid > 0.5) {
        float shown = step(1.0 - mix(0.16, 0.60, ParamB) - 0.3 * Drop, seed);
        light.r += inside * shown * (0.17 + 0.36 * rib + 0.9 * ring + 0.12 * Drop);
        light.g += inside * (1.0 - shown) * 0.025 + inside * held * 0.3;
        light.r += line * 0.07;
        light *= variant > 2.5 ? 1.9 : 1.0;                       // thin dashes need more light than broad rows
    } else {
        light.r += line * (0.075 + 0.34 * rib + 1.1 * ring + 0.22 * Drop);
        light.r += inside * (held * 0.55 + ring * 0.22 + Drop * step(0.72, seed) * 0.42);
        light.g += line * from_mouth * 0.30 + inside * from_mouth * 0.02;
    }
    light.g += inside * spark * 0.55;
    light.b += inside * spark * 0.55 * step(0.975, hash(id + 3.0 + mod(floor(Beat * 2.0 + 0.5), 289.0))) + line * ring * 0.25 + line * Drop * 0.3;
    light *= fog * key;
    light.r += exp(-pow((log(r) - ring_at) / 0.06, 2.0)) * Kick * 0.45 * wall;       // the ring front itself
    light.g += rail * (0.02 + 0.55 * Snare) * smoothstep(0.03, 0.35, r);

    // the far mouth: a small bright throat with a thin rim
    float d = length(p - mouth_at);
    float throat = 1.0 - smoothstep(opening * 0.55 - px, opening * 0.55 + px, d);
    float rim = 1.0 - smoothstep(0.0012, 0.0012 + 1.5 * px, abs(d - opening));
    light.g += throat * (0.45 + 0.35 * d / opening) + rim * 0.45 + exp(-d / opening) * 0.07;
    light.b += exp(-pow(d / (opening * 0.30), 2.0)) * (0.55 + 0.45 * Drop);

    gl_FragColor = vec4(clamp(light, 0.0, 1.0), 1.0);
}
